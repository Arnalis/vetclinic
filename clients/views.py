from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import ClientProfileForm
from users.models import Profiles
from .models import Clients
from appointments.models import Appointments
from appointments.forms import PatientForm
from .models import Patients

#Для авы
from django.views.decorators.http import require_POST
from django.http import JsonResponse

#Логи
from logs.utils import log_action  # <-- Добавьте импорт в самом верху файла


# Личный кабинет
@login_required
def profile_view(request):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    
    # Получаем записи текущего клиента (через его питомцев)
    appointments = Appointments.objects.filter(patient__client=client).order_by('-appointment_date', '-appointment_time')
    
    return render(request, 'account/profile.html', {
        'profile': profile,
        'appointments': appointments,
    })

# Редактирование данных профиля
@login_required
def edit_profile(request):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    if request.method == 'POST':
        form = ClientProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Данные успешно обновлены!')
            return redirect('profile')
    else:
        form = ClientProfileForm(instance=profile)
    return render(request, 'account/edit_profile.html', {'form': form})

# Отмена записи
@login_required
def cancel_appointment(request, appointment_id):
    appointment = get_object_or_404(Appointments, id=appointment_id, patient__client__profile__users_data=request.user)
    if appointment.status == 'scheduled':
        appointment.status = 'cancelled'
        appointment.save()
        messages.success(request, 'Запись успешно отменена.')
    else:
        messages.error(request, 'Эту запись уже нельзя отменить.')
       

@login_required
def cancel_appointment(request, appointment_id):
    appointment = get_object_or_404(Appointments, id=appointment_id, patient__client__profile__users_data=request.user)
    if appointment.status == 'scheduled':
        appointment.status = 'cancelled'
        appointment.save()
        # <-- ДОБАВЬТЕ ЭТУ СТРОКУ ВНУТРЬ ФУНКЦИИ:
        log_action(request, f'Клиент отменил запись #{appointment_id}', 'Appointments', appointment_id)
        messages.success(request, 'Запись успешно отменена.')
    else:
        messages.error(request, 'Эту запись уже нельзя отменить.')
    return redirect('profile')
    


#Добавление фото питомца
@login_required
def edit_patient(request, patient_id):
    # Проверяем, что питомец принадлежит текущему пользователю
    patient = get_object_or_404(Patients, id=patient_id, client__profile__users_data=request.user)
    
    if request.method == 'POST':
        # request.FILES нужен для загрузки фото
        form = PatientForm(request.POST, request.FILES, instance=patient)
        if form.is_valid():
            form.save()
            messages.success(request, 'Данные питомца успешно обновлены!')
            return redirect('profile')
    else:
        form = PatientForm(instance=patient)
        
    return render(request, 'patients/edit_patient.html', {'form': form, 'patient': patient})

#Редактировать аватар
@login_required
@require_POST
def edit_avatar(request):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    
    if request.FILES.get('avatar'):
        profile.avatar = request.FILES['avatar']
        profile.save()
        return JsonResponse({'status': 'success', 'url': profile.avatar.url})
    
    return JsonResponse({'status': 'error'}, status=400)