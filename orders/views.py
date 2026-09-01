from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from .models import Orders

@login_required
def pharmacist_orders(request):
    # Проверяем роль. Если не фармацевт и не админ - запрещаем доступ
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
    
    orders = Orders.objects.all().order_by('-order_date')
    return render(request, 'orders/pharmacist_orders.html', {'orders': orders})