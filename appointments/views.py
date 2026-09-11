from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from datetime import datetime, timedelta
from django.utils import timezone
from .forms import AppointmentForm, PatientForm, MedicalRecordForm
from .models import Services, Doctors, Appointments, MedicalRecords
from clients.models import Clients, Profiles, Patients

#Логи
from logs.utils import log_action

#Авг рейтинг
from django.db.models import Avg, Count, Q
from .forms import ReviewForm
from .models import Reviews

def update_statuses():
    now = timezone.localtime()
    appointments = Appointments.objects.filter(status__in=['scheduled', 'in_progress'])
    for apt in appointments:
        if apt.appointment_date and apt.appointment_time:
            start_dt = timezone.make_aware(datetime.combine(apt.appointment_date, apt.appointment_time))
            end_dt = start_dt + timedelta(minutes=apt.duration)
            if now > end_dt:
                apt.status = 'completed'
                apt.save()
            elif now >= start_dt and now <= end_dt:
                apt.status = 'in_progress'
                apt.save()
    return appointments

def home(request):
    services = Services.objects.all()[:6]
    return render(request, 'home.html', {'services': services})

def about(request):
    # Передаем врачей, чтобы показать команду на странице
    doctors = Doctors.objects.all()
    return render(request, 'about.html', {'doctors': doctors})

def doctors_list(request):
    specializations = Doctors.objects.values_list('specialization', flat=True).distinct()
    selected_specialization = request.GET.get('specialization', '')
    
    doctors = Doctors.objects.all()
    if selected_specialization:
        doctors = doctors.filter(specialization=selected_specialization)
    
    # Аннотируем средний рейтинг и количество отзывов
    doctors = doctors.annotate(
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_published=True)),
        reviews_count=Count('reviews', filter=Q(reviews__is_published=True))
    )
    
    return render(request, 'doctors.html', {
        'doctors': doctors,
        'specializations': specializations,
        'selected_specialization': selected_specialization,
    })

@login_required
def add_patient(request):
    if request.method == 'POST':
        form = PatientForm(request.POST)
        if form.is_valid():
            profile = Profiles.objects.get_or_create(users_data=request.user)[0]
            client = Clients.objects.get_or_create(profile=profile)[0]
            patient = form.save(commit=False)
            patient.client = client
            patient.save()
            messages.success(request, 'Питомец успешно добавлен! Теперь вы можете записаться на приём.')
            return redirect('doctors_list')
    else:
        form = PatientForm()
    return render(request, 'patients/add_patient.html', {'form': form})

@login_required
def appointment_create(request, doctor_id):
    doctor = get_object_or_404(Doctors, id=doctor_id)
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    
    patients = Patients.objects.filter(client=client)
    if not patients:
        messages.info(request, 'Для записи на приём вам нужно сначала добавить питомца.')
        return redirect('add_patient')
    
    available_slots = []  # Инициализируем
    
    if request.method == 'POST':
        date = request.POST.get('appointment_date')
        post_data = request.POST.copy()
        post_data['doctor'] = doctor_id
        form = AppointmentForm(post_data, user=request.user, doctor=doctor, date=date)
        if form.is_valid():
            appointment = form.save(commit=False)
            appointment.doctor = doctor
            appointment.status = 'scheduled'
            appointment.save()

            log_action(request, f'Клиент записался на приём к врачу {doctor.profile.second_name}', 'Appointments', appointment.id) #Логирование

            messages.success(request, 'Вы успешно записались на приём!')
            return redirect('home')
        else:
            available_slots = form.fields['appointment_time'].choices if date else []
    else:
        date = request.GET.get('appointment_date')
        patient_id = request.GET.get('patient')
        initial_data = {'doctor': doctor, 'appointment_date': date}
        if patient_id:
            initial_data['patient'] = patient_id
        form = AppointmentForm(user=request.user, doctor=doctor, date=date, initial=initial_data)
        available_slots = form.fields['appointment_time'].choices if date else []
    
    return render(request, 'appointment_create.html', {'form': form, 'doctor': doctor, 'available_slots': available_slots})

def is_doctor(user):
    return user.is_authenticated and (user.role == 'doctor' or user.is_superuser)

@login_required
@user_passes_test(is_doctor)
def doctor_dashboard(request):
    update_statuses()
    appointments = Appointments.objects.filter(doctor__profile__users_data=request.user).order_by('-appointment_date', '-appointment_time')
    return render(request, 'doctors/dashboard.html', {'appointments': appointments})

@login_required
@user_passes_test(is_doctor)
def doctor_appointment_detail(request, appointment_id):
    appointment = get_object_or_404(Appointments, id=appointment_id, doctor__profile__users_data=request.user)
    record, created = MedicalRecords.objects.get_or_create(appointment=appointment)
    if request.method == 'POST':
        form = MedicalRecordForm(request.POST, instance=record)
        if form.is_valid():
            form.save()
            appointment.status = 'completed'
            appointment.save()

            log_action(request, f'Врач завершил приём #{appointment_id}', 'Appointments', appointment_id) #Логирование
            messages.success(request, 'Медицинская карта сохранена, прием завершен!')
            return redirect('doctor_dashboard')
    else:
        form = MedicalRecordForm(instance=record)
    return render(request, 'doctors/appointment_detail.html', {'form': form, 'appointment': appointment})

@login_required
def delete_appointment(request, appointment_id):
    appointment = get_object_or_404(Appointments, id=appointment_id, patient__client__profile__users_data=request.user)
    if appointment.status == 'cancelled':
        appointment.delete()
        messages.success(request, 'Отмененная запись удалена из истории.')
    else:
        messages.error(request, 'Можно удалить только отмененные записи.')
    return redirect('profile')


@login_required
def review_create(request, appointment_id):
    # Находим завершённый приём текущего клиента
    appointment = get_object_or_404(
        Appointments,
        id=appointment_id,
        patient__client__profile__users_data=request.user,
        status='completed'
    )
    
    client = appointment.patient.client
    doctor = appointment.doctor
    
    # Проверяем, не оставлен ли уже отзыв (unique_together)
    if Reviews.objects.filter(doctor=doctor, client=client).exists():
        messages.info(request, 'Вы уже оставляли отзыв об этом враче.')
        return redirect('profile')
    
    if request.method == 'POST':
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.doctor = doctor
            review.client = client
            review.save()
            
            log_action(request, f'Клиент оставил отзыв врачу {doctor.profile.second_name} ({review.rating}★)', 'Reviews', review.id)
            messages.success(request, 'Спасибо за ваш отзыв!')
            return redirect('profile')
    else:
        form = ReviewForm()
    
    return render(request, 'reviews/review_form.html', {
        'form': form,
        'appointment': appointment,
        'doctor': doctor,
    })