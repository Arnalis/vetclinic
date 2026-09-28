from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Q
from django.views.decorators.http import require_POST
from django.http import JsonResponse
from django.utils import timezone

from .forms import ClientProfileForm
from .models import Clients, Patients

from users.models import Profiles
from appointments.models import Appointments, Reviews
from appointments.forms import PatientForm
from orders.models import Orders, OrderDrugs, OrderServices
from invoices.models import Invoices
from pharmacy.models import Drugs

from discounts.services import (
    get_applicable_discounts, calculate_total,
    apply_discounts_to_invoice, award_bonuses
)
from decimal import Decimal

from logs.utils import log_action


# ======================== ЛИЧНЫЙ КАБИНЕТ ========================

@login_required
def profile_view(request):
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


# ======================== ПРИЁМЫ ========================

@login_required
def cancel_appointment(request, appointment_id):
    appointment = get_object_or_404(
        Appointments, id=appointment_id,
        patient__client__profile__users_data=request.user
    )
    if appointment.status == 'scheduled':
        appointment.status = 'cancelled'
        appointment.save()
        log_action(request, f'Клиент отменил запись #{appointment_id}', 'Appointments', appointment_id)
        messages.success(request, 'Запись успешно отменена.')
    else:
        messages.error(request, 'Эту запись уже нельзя отменить.')
    return redirect('profile')


@login_required
def my_appointments(request):
    """Список приёмов клиента с оплатой."""
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]

    appointments = Appointments.objects.filter(
        patient__client=client
    ).select_related('doctor__profile', 'patient').order_by('-appointment_date', '-appointment_time')

    return render(request, 'account/my_appointments.html', {'appointments': appointments})


@login_required
def pay_appointment(request, appointment_id):
    """Оплата приёма с системой скидок."""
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
        appointment.service_price = appointment.doctor.price or Decimal('0.00')
        appointment.save()

    base_amount = appointment.service_price

    # === РАСЧЁТ СКИДОК ===
    promo_code = request.GET.get('promo', '').strip() or request.POST.get('promo_code', '').strip()
    discounts, error = get_applicable_discounts(client, base_amount, promo_code)
    final_amount, total_discount = calculate_total(base_amount, discounts)

    if request.method == 'POST':
        if error:
            messages.error(request, error)
            return redirect(f'/appointment/{appointment_id}/pay/?promo={promo_code}')

        payment_method = request.POST.get('payment_method', 'card')

        # 1. Создаём чек, привязанный К ПРИЁМУ
        invoice = Invoices.objects.create(
            order=None,
            appointment=appointment,
            discount_amount=total_discount,
            final_amount=final_amount,
            issue_date=timezone.now().date(),
            paid_date=timezone.now().date(),
            status='paid',
            payment_method=payment_method,
        )

        # 2. Сохраняем применённые скидки
        if discounts:
            apply_discounts_to_invoice(invoice, discounts)

        # 3. Обновляем статус приёма
        appointment.payment_status = 'paid'
        appointment.payment_method = payment_method
        appointment.paid_at = timezone.now()
        appointment.save()

        # 4. Начисляем бонусы
        bonus = award_bonuses(client, final_amount)

        log_action(
            request,
            f'Клиент оплатил приём #{appointment.id}. Сумма: {final_amount} ₽ (скидка: {total_discount} ₽)',
            'Appointments',
            appointment.id
        )

        messages.success(
            request,
            f'Оплата прошла успешно! Скидка: {total_discount:.2f} ₽. Начислено бонусов: {bonus:.2f}'
        )
        return redirect('my_appointments')

    return render(request, 'account/pay_appointment.html', {
        'appointment': appointment,
        'base_amount': base_amount,
        'total_discount': total_discount,
        'final_amount': final_amount,
        'discounts': discounts,
        'promo_code': promo_code,
        'error': error,
        'bonus_balance': client.bonus_balance,
    })

# ======================== ПИТОМЦЫ ========================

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


# ======================== АВАТАР ========================

@login_required
@require_POST
def edit_avatar(request):
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]

    if request.FILES.get('avatar'):
        profile.avatar = request.FILES['avatar']
        profile.save()
        return JsonResponse({'status': 'success', 'url': profile.avatar.url})

    return JsonResponse({'status': 'error'}, status=400)


# ======================== МОИ ЗАКАЗЫ (АПТЕКА) ========================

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