from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Q
from django.views.decorators.http import require_POST
from django.http import JsonResponse
from django.utils import timezone
from django.db import transaction

from .forms import ClientProfileForm
from .models import Clients, Patients

from users.models import Profiles
from appointments.models import Appointments, Reviews
from appointments.forms import PatientForm
from orders.models import Orders, OrderDrugs, OrderServices
from invoices.models import Invoices
from payments.services import PaymentService
from appointments.services import update_statuses
from pharmacy.models import Drugs

from logs.utils import log_action


#  ЛК

@login_required
def profile_view(request):
    update_statuses()
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]

    appointments = Appointments.objects.filter(
        patient__client=client
    ).order_by('-appointment_date', '-appointment_time')

    # Список ID врачей, которым клиент уже оставил отзыв
    reviewed_doctor_ids = list(
        Reviews.objects.filter(client=client).values_list('doctor_id', flat=True)
    )

    return render(request, 'account/profile.html', {
        'profile': profile,
        'appointments': appointments,
        'reviewed_doctor_ids': reviewed_doctor_ids,
    })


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


#  ПРИЁМЫ 

@login_required
@require_POST
def cancel_appointment(request, appointment_id):
    appointment = get_object_or_404(
        Appointments, id=appointment_id,
        patient__client__profile__users_data=request.user
    )
    if appointment.status == 'scheduled':
        reason = request.POST.get('reason', '').strip() or 'Отменено клиентом'
        appointment.status = 'cancelled'
        appointment.cancel_reason = reason[:500]
        appointment.save()   # слот освобождается автоматически, уведомления — в appointments/signals.py
        log_action(request, f'Клиент отменил запись #{appointment_id}: {reason[:100]}',
                   'Appointments', appointment_id)
        messages.success(request, 'Запись успешно отменена.')
    else:
        messages.error(request, 'Эту запись уже нельзя отменить.')
    return redirect('profile')


@login_required
def my_appointments(request):
    """Список приёмов клиента с оплатой."""
    update_statuses()
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]

    appointments = Appointments.objects.filter(
        patient__client=client
    ).select_related('doctor__profile', 'patient').order_by('-appointment_date', '-appointment_time')

    return render(request, 'account/my_appointments.html', {'appointments': appointments})


@login_required
def pay_appointment(request, appointment_id):
    """Оплата приёма (симуляция платёжного шлюза) через PaymentService."""
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]

    appointment = get_object_or_404(
        Appointments, id=appointment_id, patient__client=client
    )

    if appointment.status != 'completed':
        messages.error(request, 'Оплата доступна только после завершения приёма.')
        return redirect('my_appointments')

    if appointment.payment_status != 'pending_payment':
        messages.info(request, 'Этот приём не требует оплаты.')
        return redirect('my_appointments')

    if not appointment.service_price or appointment.service_price == 0:
        appointment.service_price = appointment.doctor.price or 0
        appointment.save()

    promo_code = (request.POST.get('promo_code') or request.GET.get('promo_code') or '').strip()
    pricing = PaymentService.preview(client, appointment.service_price, promo_code)

    if request.method == 'POST':
        if promo_code and pricing.promo_error:
            messages.error(request, pricing.promo_error)
        else:
            payment_method = request.POST.get('payment_method', 'card')
            with transaction.atomic():
                order = Orders.objects.create(
                    client=client, pharmacist=None, order_date=timezone.now(),
                    total_amount=appointment.service_price, order_status='completed')

                OrderServices.objects.create(
                    order=order, service=None, quantity=1,
                    unit_price=appointment.service_price,
                    service_name=f'Приём врача: {appointment.doctor.profile.second_name}',
                    subtotal=appointment.service_price, appointment=appointment)

                PaymentService.pay(
                    request, client=client, order=order, subtotal=appointment.service_price,
                    payment_method=payment_method, promo_code=promo_code,
                    log_text=f'Клиент оплатил приём #{appointment.id}',
                    log_model='Appointments', log_id=appointment.id)

                appointment.payment_status = 'paid'
                appointment.payment_method = payment_method
                appointment.paid_at = timezone.now()
                appointment.save()

            messages.success(request, 'Оплата прошла успешно! Чек отправлен на почту.')
            return redirect('my_appointments')

    return render(request, 'account/pay_appointment.html', {
        'appointment': appointment, 'pricing': pricing, 'promo_code': promo_code,
    })


#  ПИТОМЦЫ 

@login_required
def edit_patient(request, patient_id):
    patient = get_object_or_404(
        Patients, id=patient_id,
        client__profile__users_data=request.user
    )

    if request.method == 'POST':
        form = PatientForm(request.POST, request.FILES, instance=patient)
        if form.is_valid():
            form.save()
            messages.success(request, 'Данные питомца успешно обновлены!')
            return redirect('profile')
    else:
        form = PatientForm(instance=patient)

    return render(request, 'patients/edit_patient.html', {'form': form, 'patient': patient})


#  АВАТАР 

@login_required
@require_POST
def edit_avatar(request):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]

    if request.FILES.get('avatar'):
        profile.avatar = request.FILES['avatar']
        profile.save()
        return JsonResponse({'status': 'success', 'url': profile.avatar.url})

    return JsonResponse({'status': 'error'}, status=400)


#  МОИ ЗАКАЗЫ (Аптечный модуль) 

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


@login_required
def order_detail(request, order_id):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]

    order = get_object_or_404(Orders, id=order_id, client=client)
    items = OrderDrugs.objects.filter(order=order).select_related('drug')
    invoice = Invoices.objects.filter(order=order).first()

    return render(request, 'account/order_detail.html', {
        'order': order,
        'items': items,
        'invoice': invoice,
    })
