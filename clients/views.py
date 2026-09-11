from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import ClientProfileForm
from users.models import Profiles
from .models import Clients, Patients
from appointments.models import Appointments
from appointments.forms import PatientForm
from orders.models import Orders, OrderDrugs
from invoices.models import Invoices
from pharmacy.models import Drugs
from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Q

#Для авы
from django.views.decorators.http import require_POST
from django.http import JsonResponse

#Логи
from logs.utils import log_action

#Рейтинг
from appointments.models import Reviews  #


# Личный кабинет


@login_required
def profile_view(request):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    
    appointments = Appointments.objects.filter(patient__client=client).order_by('-appointment_date', '-appointment_time')
    
    # Список ID врачей, которым клиент уже оставил отзыв
    reviewed_doctor_ids = list(
        Reviews.objects.filter(client=client).values_list('doctor_id', flat=True)
    )
    
    return render(request, 'account/profile.html', {
        'profile': profile,
        'appointments': appointments,
        'reviewed_doctor_ids': reviewed_doctor_ids,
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

# Список заказов клиента
@login_required
def my_orders(request):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    
    orders = Orders.objects.filter(client=client).order_by('-order_date').prefetch_related('items__drug')
    
    query = request.GET.get('q', '').strip()
    if query:
        similar_drug_ids = list(
            Drugs.objects.annotate(
                similarity=TrigramSimilarity('name', query)
            ).filter(similarity__gt=0.15).values_list('id', flat=True)
        )
        
        q_filter = Q(items__drug_id__in=similar_drug_ids)
        q_filter |= Q(items__drug__name__icontains=query)
        if query.isdigit():
            q_filter |= Q(id=int(query))
        
        orders = orders.filter(q_filter).distinct()
    
    status_filter = request.GET.get('status', '').strip()
    if status_filter:
        orders = orders.filter(order_status=status_filter)
    
    return render(request, 'account/my_orders.html', {
        'orders': orders,
        'query': query,
        'status_filter': status_filter,
    })

# Детали конкретного заказа
@login_required
def order_detail(request, order_id):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    
    # Проверяем, что заказ принадлежит этому клиенту (иначе - 404)
    order = get_object_or_404(Orders, id=order_id, client=client)
    items = OrderDrugs.objects.filter(order=order).select_related('drug')
    
    # Ищем связанный чек
    invoice = Invoices.objects.filter(order=order).first()
    
    return render(request, 'account/order_detail.html', {
        'order': order,
        'items': items,
        'invoice': invoice,
    })