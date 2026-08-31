from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import AppointmentForm, PatientForm
from .models import Services, Doctors
from clients.models import Clients, Profiles, Patients

def home(request):
    services = Services.objects.all()[:6]
    return render(request, 'home.html', {'services': services})

def doctors_list(request):
    # Получаем все уникальные специальности из базы данных
    specializations = Doctors.objects.values_list('specialization', flat=True).distinct()
    
    # Получаем выбранную специальность из GET-параметра (если есть)
    selected_specialization = request.GET.get('specialization', '')
    
    # Фильтруем врачей в зависимости от выбора
    if selected_specialization:
        doctors = Doctors.objects.filter(specialization=selected_specialization)
    else:
        doctors = Doctors.objects.all()
    
    return render(request, 'doctors.html', {
        'doctors': doctors,
        'specializations': specializations,
        'selected_specialization': selected_specialization,
    })

# Страница добавления питомца
@login_required
def add_patient(request):
    if request.method == 'POST':
        form = PatientForm(request.POST)
        if form.is_valid():
            # Получаем профиль и клиента текущего пользователя
            profile = Profiles.objects.get_or_create(users_data=request.user)[0]
            client = Clients.objects.get_or_create(profile=profile)[0]
            
            patient = form.save(commit=False)
            patient.client = client
            patient.save()
            messages.success(request, 'Питомец успешно добавлен! Теперь вы можете записаться на приём.')
            return redirect('doctors_list')
    else:
        form = PatientForm()
    # Указываем путь с папкой, как вы и сделали
    return render(request, 'patients/add_patient.html', {'form': form})

# Страница записи на приём
@login_required
def appointment_create(request, doctor_id):
    doctor = get_object_or_404(Doctors, id=doctor_id)
    
    # 1. Гарантируем наличие Профиля и Клиента
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    
    # 2. Проверяем, есть ли у клиента питомцы
    patients = Patients.objects.filter(client=client)
    if not patients:
        messages.info(request, 'Для записи на приём вам нужно сначала добавить питомца.')
        return redirect('add_patient')
    
    # 3. Обработка формы
    if request.method == 'POST':
        form = AppointmentForm(request.POST, user=request.user)
        if form.is_valid():
            appointment = form.save(commit=False)
            appointment.doctor = doctor
            appointment.status = 'scheduled'
            appointment.save()
            messages.success(request, 'Вы успешно записались на приём!')
            return redirect('home')
    else:
        form = AppointmentForm(user=request.user)
    
    return render(request, 'appointment_create.html', {'form': form, 'doctor': doctor})