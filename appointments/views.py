from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.utils import timezone
from django.db import transaction
from django.db.models import Avg, Count, Q

from .forms import AppointmentForm, PatientForm, MedicalRecordForm, ReviewForm, PrescriptionFormSet
from .services import update_statuses
from .models import Services, Doctors, Appointments, MedicalRecords, Reviews
from users.models import Profiles
from clients.models import Clients, Patients
from pharmacy.models import Drugs

from logs.utils import log_action


# ======================== ПУБЛИЧНЫЕ СТРАНИЦЫ ========================

def home(request):
    services = Services.objects.all()[:6]
    return render(request, 'home.html', {'services': services})


def about(request):
    doctors = Doctors.objects.all()
    return render(request, 'about.html', {'doctors': doctors})


def doctors_list(request):
    specializations = Doctors.objects.values_list('specialization', flat=True).distinct()
    selected_specialization = request.GET.get('specialization', '')

    doctors = Doctors.objects.all()
    if selected_specialization:
        doctors = doctors.filter(specialization=selected_specialization)

    doctors = doctors.annotate(
        avg_rating=Avg('reviews__rating', filter=Q(reviews__is_published=True)),
        reviews_count=Count('reviews', filter=Q(reviews__is_published=True))
    )

    return render(request, 'doctors.html', {
        'doctors': doctors,
        'specializations': specializations,
        'selected_specialization': selected_specialization,
    })


# ======================== ПИТОМЦЫ И ЗАПИСЬ ========================

@login_required
def add_patient(request):
    if request.method == 'POST':
        form = PatientForm(request.POST, request.FILES)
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

    available_slots = []

    if request.method == 'POST':
        date = request.POST.get('appointment_date')
        post_data = request.POST.copy()
        post_data['doctor'] = doctor_id
        with transaction.atomic():
            # блокируем строку врача: две одновременные записи на один слот невозможны
            Doctors.objects.select_for_update().get(pk=doctor.pk)
            # слот проверяется заново уже под блокировкой (форма: get_available_slots + clean)
            form = AppointmentForm(post_data, user=request.user, doctor=doctor, date=date)
            if form.is_valid():
                appointment = form.save(commit=False)
                appointment.doctor = doctor
                appointment.status = 'scheduled'
                appointment.save()

                log_action(
                    request,
                    f'Клиент записался на приём к врачу {doctor.profile.second_name}',
                    'Appointments',
                    appointment.id
                )
                messages.success(request, 'Вы успешно записались на приём!')
                return redirect('home')
        available_slots = form.fields['appointment_time'].choices if date else []
    else:
        date = request.GET.get('appointment_date')
        patient_id = request.GET.get('patient')
        initial_data = {'doctor': doctor, 'appointment_date': date}
        if patient_id:
            initial_data['patient'] = patient_id
        form = AppointmentForm(user=request.user, doctor=doctor, date=date, initial=initial_data)
        available_slots = form.fields['appointment_time'].choices if date else []

    return render(request, 'appointment_create.html', {
        'form': form,
        'doctor': doctor,
        'available_slots': available_slots,
    })


# ======================== ПАНЕЛЬ ВРАЧА ========================

def is_doctor(user):
    return user.is_authenticated and (user.role == 'doctor' or user.is_superuser)


@login_required
@user_passes_test(is_doctor)
def doctor_dashboard(request):
    update_statuses()
    appointments = Appointments.objects.filter(
        doctor__profile__users_data=request.user
    ).select_related('patient__client__profile')

    show_all = request.GET.get('show') == 'all'
    if not show_all:
        # расписание на сегодня (и предстоящие); завершённые за сегодня тоже видны
        appointments = appointments.filter(appointment_date__gte=timezone.localdate())
    appointments = appointments.order_by('appointment_date', 'appointment_time') if not show_all \
        else appointments.order_by('-appointment_date', '-appointment_time')
    return render(request, 'doctors/dashboard.html', {'appointments': appointments, 'show_all': show_all})


LOCKED_STATUSES = ('completed', 'cancelled', 'no_show')


@login_required
@user_passes_test(is_doctor)
def doctor_appointment_detail(request, appointment_id):
    update_statuses()
    appointment = get_object_or_404(
        Appointments,
        id=appointment_id,
        doctor__profile__users_data=request.user
    )
    # Открытие карты = клиент пришёл (защита от автоматической «Неявки»)
    record, created = MedicalRecords.objects.get_or_create(appointment=appointment)
    locked = appointment.status in LOCKED_STATUSES

    if request.method == 'POST':
        if locked:
            messages.error(request, 'Приём уже закрыт: редактирование медицинской карты заблокировано.')
            return redirect('doctor_appointment_detail', appointment_id=appointment.id)

        form = MedicalRecordForm(request.POST, instance=record)
        formset = PrescriptionFormSet(request.POST, instance=record)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                record = form.save()

                today = timezone.localdate()
                for rx in formset.save(commit=False):
                    rx.record = record
                    rx.issued_date = today
                    rx.save()
                for rx in formset.deleted_objects:
                    rx.delete()

                items = record.medical_record_references.select_related('drug')
                record.prescriptions = '; '.join(
                    f'{p.drug.name} {p.dosage}, {p.frequency}, {p.duration} дн.' for p in items)
                record.save(update_fields=['prescriptions'])

                appointment.status = 'completed'
                # Автоматически выставляем статус "Ожидает оплаты"
                if appointment.payment_status == 'unpaid':
                    appointment.payment_status = 'pending_payment'
                    appointment.service_price = appointment.doctor.price or 0
                appointment.save()

            log_action(
                request,
                f'Врач завершил приём #{appointment_id}',
                'Appointments',
                appointment_id
            )
            messages.success(request, 'Медицинская карта сохранена, прием завершен!')
            return redirect('doctor_dashboard')
    else:
        form = MedicalRecordForm(instance=record)
        formset = PrescriptionFormSet(instance=record)

    if locked:
        for f in form.fields.values():
            f.disabled = True
        for pf in formset.forms:
            for f in pf.fields.values():
                f.disabled = True

    return render(request, 'doctors/appointment_detail.html', {
        'form': form,
        'formset': formset,
        'appointment': appointment,
        'locked': locked,
        'rx_drugs_exist': Drugs.objects.filter(prescription_required=True).exists(),
    })


# ======================== УДАЛЕНИЕ ЗАПИСЕЙ ========================

@login_required
def delete_appointment(request, appointment_id):
    appointment = get_object_or_404(
        Appointments,
        id=appointment_id,
        patient__client__profile__users_data=request.user
    )
    if appointment.status == 'cancelled':
        appointment.delete()
        messages.success(request, 'Отмененная запись удалена из истории.')
    else:
        messages.error(request, 'Можно удалить только отмененные записи.')
    return redirect('profile')


# ======================== ОТЗЫВЫ О ВРАЧАХ ========================

@login_required
def review_create(request, appointment_id):
    appointment = get_object_or_404(
        Appointments,
        id=appointment_id,
        patient__client__profile__users_data=request.user,
        status='completed'
    )

    client = appointment.patient.client
    doctor = appointment.doctor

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

            log_action(
                request,
                f'Клиент оставил отзыв врачу {doctor.profile.second_name} ({review.rating}★)',
                'Reviews',
                review.id
            )
            messages.success(request, 'Спасибо за ваш отзыв!')
            return redirect('profile')
    else:
        form = ReviewForm()

    return render(request, 'reviews/review_form.html', {
        'form': form,
        'appointment': appointment,
        'doctor': doctor,
    })
