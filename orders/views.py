from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.contrib import messages
from django.db import transaction
from django.views.decorators.http import require_POST
from .models import Orders, OrderDrugs
from pharmacy.models import Drugs
from invoices.models import Invoices

from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Q

# Логи
from logs.utils import log_action
from pharmacy.services import get_pharmacist, restore_stock_for_order


@login_required
def pharmacist_orders(request):
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
    
    orders = Orders.objects.all().order_by('-order_date').prefetch_related('items__drug')
    
    query = request.GET.get('q', '').strip()
    if query:
        similar_drug_ids = list(
            Drugs.objects.annotate(
                similarity=TrigramSimilarity('name', query)
            ).filter(similarity__gt=0.15).values_list('id', flat=True)
        )
        
        q_filter = Q(items__drug_id__in=similar_drug_ids)
        q_filter |= Q(items__drug__name__icontains=query)
        q_filter |= Q(client__profile__users_data__email__icontains=query)
        if query.isdigit():
            q_filter |= Q(id=int(query))
        
        orders = orders.filter(q_filter).distinct()
    
    status_filter = request.GET.get('status', '').strip()
    if status_filter:
        orders = orders.filter(order_status=status_filter)
    
    return render(request, 'orders/pharmacist_orders.html', {
        'orders': orders,
        'query': query,
        'status_filter': status_filter,
    })

@login_required
def pharmacist_order_detail(request, order_id):
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен.")
    
    order = get_object_or_404(Orders, id=order_id)
    items = OrderDrugs.objects.filter(order=order).select_related('drug')
    invoice = Invoices.objects.filter(order=order).first()
    
    return render(request, 'orders/order_detail.html', {
        'order': order,
        'items': items,
        'invoice': invoice,
    })


# Допустимые переходы статусов заказа (обработка заказа фармацевтом)
ORDER_TRANSITIONS = {
    'pending': ['processing', 'cancelled'],
    'processing': ['completed', 'cancelled'],
    'completed': [],
    'cancelled': [],
}


@login_required
@require_POST
def pharmacist_order_status(request, order_id):
    """Смена статуса заказа: pending -> processing -> completed / cancelled."""
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен.")

    new_status = request.POST.get('status', '')
    with transaction.atomic():
        order = get_object_or_404(Orders.objects.select_for_update(), id=order_id)
        if new_status not in ORDER_TRANSITIONS.get(order.order_status, []):
            messages.error(request, 'Недопустимая смена статуса заказа.')
            return redirect('pharmacist_order_detail', order_id=order.id)

        pharmacist = get_pharmacist(request.user)
        if pharmacist and order.pharmacist_id is None:
            order.pharmacist = pharmacist
        order.order_status = new_status
        order.save()

        if new_status == 'cancelled':
            restored = restore_stock_for_order(order, pharmacist)
            messages.info(request, f'Товар возвращён на склад: {restored} шт.')

    log_action(request, f'Статус заказа #{order.id} изменён на «{order.get_order_status_display()}»',
               'Orders', order.id)
    messages.success(request, f'Статус заказа #{order.id}: {order.get_order_status_display()}.')
    return redirect('pharmacist_order_detail', order_id=order.id)
