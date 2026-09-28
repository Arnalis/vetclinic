from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import HttpResponseForbidden
from django.http import JsonResponse
from django.contrib.postgres.search import TrigramSimilarity
from .models import Drugs, Inventory, StockMovement
from orders.models import Orders, OrderDrugs, Cart, CartItem
from clients.models import Clients, Profiles
from invoices.models import Invoices
from discounts.services import get_applicable_discounts, calculate_total, apply_discounts_to_invoice, award_bonuses

#Логи
from logs.utils import log_action

def catalog(request):
    query = request.GET.get('q', '').strip()
    drugs = Drugs.objects.all()
    
    if query:
        # Проверяем похожесть названия и описания
        drugs = drugs.annotate(
            similarity=TrigramSimilarity('name', query)
        ).filter(similarity__gt=0.1).order_by('-similarity')
    
    return render(request, 'pharmacy/catalog.html', {'drugs': drugs, 'query': query})

def drug_detail(request, pk):
    drug = get_object_or_404(Drugs, pk=pk)
    # Находим наличие этого препарата на складе (если есть)
    inventory = Inventory.objects.filter(drug=drug).first()
    return render(request, 'pharmacy/drug_detail.html', {'drug': drug, 'inventory': inventory})

# ================= КОРЗИНА =================

# Получаем или создаем корзину для авторизованного пользователя
def get_client_cart(user):
    profile = Profiles.objects.get_or_create(users_data=user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    cart, _ = Cart.objects.get_or_create(client=client)
    return cart

# Переносим товары из сессии в БД, если гость вошел в аккаунт
def merge_session_to_db(user, session_cart):
    if not session_cart:
        return
    cart = get_client_cart(user)
    for drug_id, qty in session_cart.items():
        drug = Drugs.objects.filter(id=int(drug_id)).first()
        if drug:
            item, created = CartItem.objects.get_or_create(cart=cart, drug=drug)
            if created:
                item.quantity = qty
            else:
                item.quantity += qty
            item.save()

def cart_add(request, drug_id):
    drug = get_object_or_404(Drugs, id=drug_id)
    inventory = Inventory.objects.filter(drug=drug).order_by('expiry_date').first()
    
    if not inventory or inventory.quantity <= 0:
        messages.error(request, f'Товар "{drug.name}" отсутствует на складе.')
        return redirect('pharmacy_catalog')

    # Логика для авторизованного пользователя (БД)
    if request.user.is_authenticated:
        cart = get_client_cart(request.user)
        item, created = CartItem.objects.get_or_create(cart=cart, drug=drug)
        
        if created:
            new_qty = 1  # Только что создали, значит 1 штука
        else:
            new_qty = item.quantity + 1  # Уже был, значит +1
            
        if inventory.quantity < new_qty:
            messages.error(request, f'Недостаточно товара. Осталось: {inventory.quantity} шт.')
            return redirect('pharmacy_catalog')
            
        item.quantity = new_qty
        item.save()
        
    # Логика для гостя (Сессия)
    else:
        cart = request.session.get('cart', {})
        new_qty = cart.get(str(drug_id), 0) + 1
        if inventory.quantity < new_qty:
            messages.error(request, f'Недостаточно товара. Осталось: {inventory.quantity} шт.')
            return redirect('pharmacy_catalog')
        cart[str(drug_id)] = new_qty
        request.session['cart'] = cart

    messages.success(request, f'Товар "{drug.name}" добавлен в корзину!')
    log_action(request, f'Добавил товар "{drug.name}" в корзину', 'Drugs', drug.id) #Логирование
    return redirect('pharmacy_catalog')

def cart_view(request):
    cart_items = []
    total_price = 0
    
    if request.user.is_authenticated:
        cart = get_client_cart(request.user)
        items = cart.items.select_related('drug').all()
        for item in items:
            drug = item.drug
            inventory = Inventory.objects.filter(drug=drug).order_by('expiry_date').first()
            stock = inventory.quantity if inventory else 0
            subtotal = drug.price * item.quantity
            total_price += subtotal
            cart_items.append({'drug': drug, 'qty': item.quantity, 'subtotal': subtotal, 'stock': stock})
    else:
        session_cart = request.session.get('cart', {})
        for drug_id, qty in session_cart.items():
            drug = get_object_or_404(Drugs, id=int(drug_id))
            inventory = Inventory.objects.filter(drug=drug).order_by('expiry_date').first()
            stock = inventory.quantity if inventory else 0
            subtotal = drug.price * qty
            total_price += subtotal
            cart_items.append({'drug': drug, 'qty': qty, 'subtotal': subtotal, 'stock': stock})
            
    return render(request, 'pharmacy/cart.html', {'cart_items': cart_items, 'total_price': total_price})

def cart_remove(request, drug_id):
    if request.user.is_authenticated:
        cart = get_client_cart(request.user)
        CartItem.objects.filter(cart=cart, drug_id=drug_id).delete()
    else:
        cart = request.session.get('cart', {})
        if str(drug_id) in cart:
            del cart[str(drug_id)]
            request.session['cart'] = cart
    messages.success(request, 'Товар удален из корзины.')
    log_action(request, f'Удалил товар из корзины (ID: {drug_id})', 'Drugs', drug_id) #Логирование
    return redirect('cart_view')

def cart_update(request, drug_id):
    if request.method == 'POST':
        new_qty = int(request.POST.get('quantity', 1))
        drug = get_object_or_404(Drugs, id=drug_id)
        inventory = Inventory.objects.filter(drug=drug).order_by('expiry_date').first()
        available = inventory.quantity if inventory else 0
        
        if request.user.is_authenticated:
            cart = get_client_cart(request.user)
            item = CartItem.objects.filter(cart=cart, drug=drug).first()
            if new_qty <= 0:
                item.delete()
            elif available >= new_qty:
                item.quantity = new_qty
                item.save()
            else:
                messages.error(request, f'Недостаточно товара. Осталось: {available} шт.')
                return redirect('cart_view')
        else:
            cart = request.session.get('cart', {})
            if new_qty <= 0:
                del cart[str(drug_id)]
            elif available >= new_qty:
                cart[str(drug_id)] = new_qty
            else:
                messages.error(request, f'Недостаточно товара. Осталось: {available} шт.')
                return redirect('cart_view')
            request.session['cart'] = cart
            
        messages.success(request, 'Корзина обновлена.')
        log_action(request, f'Обновил количество товара (ID: {drug_id})', 'Drugs', drug_id) #Логирование
    return redirect('cart_view')


# ================= ИНВЕНТАРИЗАЦИЯ (для фармацевта) =================

@login_required
def inventory_list(request):
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
        
    items = Inventory.objects.select_related('drug', 'pharmacist').all()
    movements = StockMovement.objects.select_related('drug', 'pharmacist').all()[:10]
    
    # Находим препараты, которых НЕТ на складе (нет ни одной партии)
    drugs_on_stock = Inventory.objects.values_list('drug_id', flat=True)
    drugs_without_stock = Drugs.objects.exclude(id__in=drugs_on_stock)
    
    return render(request, 'pharmacy/inventory.html', {
        'items': items, 
        'movements': movements,
        'drugs_without_stock': drugs_without_stock,
    })

@login_required
def stock_add_new(request):
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
    
    if request.method == 'POST':
        drug_id = request.POST.get('drug')
        batch_number = request.POST.get('batch_number')
        expiry_date = request.POST.get('expiry_date')
        quantity = int(request.POST.get('quantity', 0))
        reason = request.POST.get('reason', 'Первичный приход')
        
        if not drug_id or not batch_number or not expiry_date or quantity <= 0:
            messages.error(request, 'Заполните все поля корректно.')
            return redirect('stock_add_new')
        
        drug = get_object_or_404(Drugs, id=drug_id)
        
        # Получаем профиль фармацевта (если он есть)
        pharmacist = None
        try:
            pharmacist = request.user.pharmacists_profile
        except:
            pass
        
        # Создаем новую партию
        inventory = Inventory.objects.create(
            drug=drug,
            pharmacist=pharmacist,
            quantity=quantity,
            expiry_date=expiry_date,
            batch_number=batch_number,
            status='in_stock'
        )
        
        # Создаем запись о движении
        StockMovement.objects.create(
            drug=drug,
            quantity=quantity,
            movement_type='incoming',
            pharmacist=pharmacist,
            inventory=inventory,
            reason=reason
        )
        
        messages.success(request, f'Новая партия товара "{drug.name}" успешно добавлена на склад ({quantity} шт.).')
        return redirect('pharmacist_inventory')
    
    # GET-запрос: показываем форму
    # Передаем все препараты, но помечаем те, что уже на складе
    drugs_on_stock = Inventory.objects.values_list('drug_id', flat=True)
    drugs_without_stock = Drugs.objects.exclude(id__in=drugs_on_stock)
    all_drugs = Drugs.objects.all()
    
    # Опциональный параметр: если передан drug_id в URL, предзаполняем форму
    preselected_drug_id = request.GET.get('drug_id')
    
    return render(request, 'pharmacy/stock_add_new.html', {
        'drugs_without_stock': drugs_without_stock,
        'all_drugs': all_drugs,
        'preselected_drug_id': preselected_drug_id,
        'today': timezone.now().date(),
    })

@login_required
def stock_delete(request, inventory_id):
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
    
    inventory = get_object_or_404(Inventory, id=inventory_id)
    
    # Проверяем: если по этой партии были движения КРОМЕ первичного прихода — нельзя удалять
    # (то есть товар уже продавался/списывался, удаление нарушит историю)
    movements_count = StockMovement.objects.filter(
        inventory=inventory, 
        movement_type__in=['write_off', 'adjustment']
    ).count()
    
    if movements_count > 0:
        messages.error(request, f'Партию "{inventory.batch_number}" нельзя удалить: по ней уже были операции списания. Используйте полное списание.')
        return redirect('pharmacist_inventory')
    
    if request.method == 'POST':
        # Пользователь подтвердил удаление
        drug_name = inventory.drug.name
        batch = inventory.batch_number
        
        # Удаляем связанные движения (первичные приходы) — они больше не актуальны
        StockMovement.objects.filter(inventory=inventory).delete()
        
        # Удаляем саму партию
        inventory.delete()
        
        messages.success(request, f'Партия "{batch}" препарата "{drug_name}" удалена.')
        return redirect('pharmacist_inventory')
    
    return render(request, 'pharmacy/stock_delete.html', {'inventory': inventory})

@login_required
def stock_incoming(request, inventory_id):
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
        
    inventory = get_object_or_404(Inventory, id=inventory_id)
    
    if request.method == 'POST':
        quantity = int(request.POST.get('quantity', 0))
        if quantity <= 0:
            messages.error(request, 'Количество должно быть больше нуля.')
            return redirect('pharmacist_inventory')
        
        inventory.quantity += quantity
        inventory.save()
        
        # Создаем запись о движении
        StockMovement.objects.create(
            drug=inventory.drug,
            quantity=quantity,
            movement_type='incoming',
            pharmacist=request.user.pharmacists_profile if hasattr(request.user, 'pharmacists_profile') else None,
            inventory=inventory,
            reason=request.POST.get('reason', '')
        )
        
        messages.success(request, f'Приход {quantity} шт. товара "{inventory.drug.name}" успешно оформлен.')
        return redirect('pharmacist_inventory')
    
    return render(request, 'pharmacy/stock_incoming.html', {'inventory': inventory})

@login_required
def stock_write_off(request, inventory_id):
    if request.user.role != 'pharmacist' and not request.user.is_superuser:
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
        
    inventory = get_object_or_404(Inventory, id=inventory_id)
    
    if request.method == 'POST':
        quantity = int(request.POST.get('quantity', 0))
        reason = request.POST.get('reason', '')
        
        if quantity <= 0 or quantity > inventory.quantity:
            messages.error(request, 'Введите корректное количество (не больше остатка).')
            return redirect('pharmacist_inventory')
        
        inventory.quantity -= quantity
        if inventory.quantity <= 0:
            inventory.status = 'low_stock'
        inventory.save()
        
        StockMovement.objects.create(
            drug=inventory.drug,
            quantity=quantity,
            movement_type='write_off',
            pharmacist=request.user.pharmacists_profile if hasattr(request.user, 'pharmacists_profile') else None,
            inventory=inventory,
            reason=reason
        )
        
        messages.success(request, f'Списание {quantity} шт. товара "{inventory.drug.name}" успешно оформлено.')
        return redirect('pharmacist_inventory')
    
    return render(request, 'pharmacy/stock_write_off.html', {'inventory': inventory})

# Страница оформления заказа
@login_required
def checkout(request):
    merge_session_to_db(request.user, request.session.get('cart', {}))
    request.session['cart'] = {}

    cart = get_client_cart(request.user)
    items = cart.items.select_related('drug').all()
    
    if not items:
        messages.error(request, 'Корзина пуста.')
        return redirect('pharmacy_catalog')

    cart_items = []
    cart_total = 0
    for item in items:
        drug = item.drug
        inventory = Inventory.objects.filter(drug=drug).order_by('expiry_date').first()
        if not inventory or inventory.quantity < item.quantity:
            messages.error(request, f'Товара "{drug.name}" не хватает на складе.')
            return redirect('cart_view')
        
        subtotal = drug.price * item.quantity
        cart_total += subtotal
        cart_items.append({'drug': drug, 'qty': item.quantity, 'subtotal': subtotal})

    # === СКИДКИ ===
    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    
    promo_code = request.GET.get('promo', '').strip() or request.POST.get('promo_code', '').strip()
    discounts, error = get_applicable_discounts(client, cart_total, promo_code)
    
    total_after_discount, total_discount = calculate_total(cart_total, discounts)

    if request.method == 'POST':
        if error:
            messages.error(request, error)
            return redirect(f'/checkout/?promo={promo_code}')
        
        payment_method = request.POST.get('payment_method', 'card')
        
        order = Orders.objects.create(
            client=client,
            pharmacist=None,
            order_date=timezone.now(),
            total_amount=total_after_discount,
            order_status='pending'
        )

        for item in cart_items:
            drug = item['drug']
            qty = item['qty']
            OrderDrugs.objects.create(
                order=order, drug=drug, quantity=qty,
                unit_price=drug.price, subtotal=drug.price * qty
            )
            inventory = Inventory.objects.filter(drug=drug).order_by('expiry_date').first()
            inventory.quantity -= qty
            if inventory.quantity <= 0:
                inventory.status = 'low_stock'
            inventory.save()

        # Создаём чек
        invoice = Invoices.objects.create(
            order=order,
            discount_amount=total_discount,
            final_amount=total_after_discount,
            issue_date=timezone.now(),
            paid_date=timezone.now(),
            status='paid',
            payment_method=payment_method
        )
        
        # Применяем скидки к чеку
        apply_discounts_to_invoice(invoice, discounts)
        
        # Начисляем бонусы клиенту
        bonus = award_bonuses(client, total_after_discount)
        
        cart.items.all().delete()
        
        messages.success(request, f'Оплата прошла успешно! Вам начислено {bonus:.2f} бонусов.')
        return redirect('order_success', order_id=order.id)

    return render(request, 'pharmacy/checkout.html', {
        'cart_items': cart_items,
        'total_price': cart_total,
        'total_discount': total_discount,
        'final_price': total_after_discount,
        'discounts': discounts,
        'promo_code': promo_code,
        'error': error,
        'bonus_balance': client.bonus_balance,
    })

# Страница успешного заказа
@login_required
def order_success(request, order_id):
    order = get_object_or_404(Orders, id=order_id, client__profile__users_data=request.user)
    return render(request, 'pharmacy/order_success.html', {'order': order})





def cart_update_ajax(request, drug_id):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Неверный запрос'})
    
    drug = get_object_or_404(Drugs, id=drug_id)
    inventory = Inventory.objects.filter(drug=drug).order_by('expiry_date').first()
    available = inventory.quantity if inventory else 0
    
    try:
        new_qty = int(request.POST.get('quantity', 1))
    except ValueError:
        return JsonResponse({'success': False, 'error': 'Неверное количество'})

    if request.user.is_authenticated:
        # Работаем с БД
        cart = get_client_cart(request.user)
        item = CartItem.objects.filter(cart=cart, drug=drug).first()
        
        if new_qty <= 0:
            if item: item.delete()
        elif available >= new_qty:
            if item:
                item.quantity = new_qty
                item.save()
            else:
                CartItem.objects.create(cart=cart, drug=drug, quantity=new_qty)
        else:
            return JsonResponse({'success': False, 'error': f'Осталось только {available} шт.'})
        
        items = cart.items.select_related('drug').all()
        total_price = sum(item.drug.price * item.quantity for item in items)
        subtotal = drug.price * new_qty
    else:
        # Работаем с сессией
        cart = request.session.get('cart', {})
        if new_qty <= 0:
            del cart[str(drug_id)]
        elif available >= new_qty:
            cart[str(drug_id)] = new_qty
        else:
            return JsonResponse({'success': False, 'error': f'Осталось только {available} шт.'})
        request.session['cart'] = cart
        
        total_price = 0
        subtotal = drug.price * new_qty
        for d_id, qty in cart.items():
            d = get_object_or_404(Drugs, id=int(d_id))
            total_price += d.price * qty

    # Возвращаем новые данные
    return JsonResponse({
        'success': True, 
        'subtotal': subtotal, 
        'total': total_price, 
        'qty': new_qty
    })