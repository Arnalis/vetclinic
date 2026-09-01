from django.shortcuts import render
from .models import Drugs

def catalog(request):
    # Выводим все лекарства из базы
    drugs = Drugs.objects.all()
    return render(request, 'pharmacy/catalog.html', {'drugs': drugs})


from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from .models import Inventory

@login_required
def inventory_list(request):
    # Проверяем роль фармацевта
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
        
    items = Inventory.objects.select_related('drug', 'pharmacist').all()
    return render(request, 'pharmacy/inventory.html', {'items': items})