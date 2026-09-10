from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from .models import Orders, OrderDrugs
from pharmacy.models import Drugs
from invoices.models import Invoices

from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Q

# Логи
from logs.utils import log_action


@login_required
def pharmacist_orders(request):
    # Проверяем роль. Если не фармацевт и не админ - запрещаем доступ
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