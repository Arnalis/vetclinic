from types import SimpleNamespace

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from django.http import HttpResponseForbidden, JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.postgres.search import TrigramSimilarity

from .models import Drugs, Inventory, StockMovement, WriteOff
from .services import (
    get_pharmacist, stock_of, valid_batches, deduct_stock, InsufficientStock,
    refresh_inventory_status, notify_expiring_batches, find_valid_prescription,
    LOW_STOCK_THRESHOLD,
)
from orders.models import Orders, OrderDrugs, Cart, CartItem
from clients.models import Clients, Profiles
from payments.services import PaymentService

from logs.utils import log_action


def _is_pharmacist(user):
    return user.role == 'pharmacist' or user.is_superuser


def _parse_qty(raw, default=0):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


# ================= КАТАЛОГ =================

def catalog(request):
    query = request.GET.get('q', '').strip()
    drugs = Drugs.objects.all()

    if query:
        drugs = drugs.annotate(
            similarity=TrigramSimilarity('name', query)
        ).filter(similarity__gt=0.1).order_by('-similarity')

    return render(request, 'pharmacy/catalog.html', {'drugs': drugs, 'query': query})


def drug_detail(request, pk):
    drug = get_object_or_404(Drugs, pk=pk)
    total = stock_of(drug)
    batch = valid_batches(drug).first()
    inventory = None
    if batch:
        # суммарный остаток по всем непросроченным партиям + данные ближайшей партии
        inventory = SimpleNamespace(quantity=total, batch_number=batch.batch_number,
                                    expiry_date=batch.expiry_date, status=batch.status)
    return render(request, 'pharmacy/drug_detail.html', {
        'drug': drug, 'inventory': inventory,
        'is_low_stock': 0 < total <= LOW_STOCK_THRESHOLD,
    })


# ================= КОРЗИНА =================

def get_client_cart(user):
    profile = Profiles.objects.get_or_create(users_data=user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]
    cart, _ = Cart.objects.get_or_create(client=client)
    return cart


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
    available = stock_of(drug)

    if available <= 0:
        messages.error(request, f'Товар "{drug.name}" отсутствует на складе.')
        return redirect('pharmacy_catalog')

    if request.user.is_authenticated:
        cart = get_client_cart(request.user)
        item, created = CartItem.objects.get_or_create(cart=cart, drug=drug)
        new_qty = 1 if created else item.quantity + 1

        if available < new_qty:
            if created:
                item.delete()
            messages.error(request, f'Недостаточно товара. Осталось: {available} шт.')
            return redirect('pharmacy_catalog')

        item.quantity = new_qty
        item.save()
    else:
        cart = request.session.get('cart', {})
        new_qty = cart.get(str(drug_id), 0) + 1
        if available < new_qty:
            messages.error(request, f'Недостаточно товара. Осталось: {available} шт.')
            return redirect('pharmacy_catalog')
        cart[str(drug_id)] = new_qty
        request.session['cart'] = cart

    messages.success(request, f'Товар "{drug.name}" добавлен в корзину!')
    if drug.prescription_required:
        messages.info(request, 'Препарат рецептурный: при оформлении заказа будет проверен '
                               'действующий рецепт, выписанный врачом клиники.')
    log_action(request, f'Добавил товар "{drug.name}" в корзину', 'Drugs', drug.id)
    return redirect('pharmacy_catalog')


def cart_view(request):
    cart_items = []
    total_price = 0

    if request.user.is_authenticated:
        cart = get_client_cart(request.user)
        rows = [(i.drug, i.quantity) for i in cart.items.select_related('drug').all()]
    else:
        rows = []
        for drug_id, qty in request.session.get('cart', {}).items():
            drug = Drugs.objects.filter(id=int(drug_id)).first()
            if drug:
                rows.append((drug, qty))

    for drug, qty in rows:
        subtotal = drug.price * qty
        total_price += subtotal
        cart_items.append({'drug': drug, 'qty': qty, 'subtotal': subtotal, 'stock': stock_of(drug)})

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
    log_action(request, f'Удалил товар из корзины (ID: {drug_id})', 'Drugs', drug_id)
    return redirect('cart_view')


def cart_update(request, drug_id):
    if request.method == 'POST':
        new_qty = _parse_qty(request.POST.get('quantity'), 1)
        drug = get_object_or_404(Drugs, id=drug_id)
        available = stock_of(drug)

        if request.user.is_authenticated:
            cart = get_client_cart(request.user)
            item = CartItem.objects.filter(cart=cart, drug=drug).first()
            if item is None:
                return redirect('cart_view')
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
            if str(drug_id) not in cart:
                return redirect('cart_view')
            if new_qty <= 0:
                del cart[str(drug_id)]
            elif available >= new_qty:
                cart[str(drug_id)] = new_qty
            else:
                messages.error(request, f'Недостаточно товара. Осталось: {available} шт.')
                return redirect('cart_view')
            request.session['cart'] = cart

        messages.success(request, 'Корзина обновлена.')
        log_action(request, f'Обновил количество товара (ID: {drug_id})', 'Drugs', drug_id)
    return redirect('cart_view')


def cart_update_ajax(request, drug_id):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Неверный запрос'})

    drug = get_object_or_404(Drugs, id=drug_id)
    available = stock_of(drug)

    try:
        new_qty = int(request.POST.get('quantity', 1))
    except ValueError:
        return JsonResponse({'success': False, 'error': 'Неверное количество'})

    if request.user.is_authenticated:
        cart = get_client_cart(request.user)
        item = CartItem.objects.filter(cart=cart, drug=drug).first()

        if new_qty <= 0:
            if item:
                item.delete()
        elif available >= new_qty:
            if item:
                item.quantity = new_qty
                item.save()
            else:
                CartItem.objects.create(cart=cart, drug=drug, quantity=new_qty)
        else:
            return JsonResponse({'success': False, 'error': f'Осталось только {available} шт.'})

        items = cart.items.select_related('drug').all()
        total_price = sum(i.drug.price * i.quantity for i in items)
        subtotal = drug.price * max(new_qty, 0)
    else:
        cart = request.session.get('cart', {})
        if new_qty <= 0:
            cart.pop(str(drug_id), None)
        elif available >= new_qty:
            cart[str(drug_id)] = new_qty
        else:
            return JsonResponse({'success': False, 'error': f'Осталось только {available} шт.'})
        request.session['cart'] = cart

        total_price = 0
        subtotal = drug.price * max(new_qty, 0)
        for d_id, qty in cart.items():
            d = Drugs.objects.filter(id=int(d_id)).first()
            if d:
                total_price += d.price * qty

    return JsonResponse({'success': True, 'subtotal': subtotal, 'total': total_price, 'qty': new_qty})


# ================= ОФОРМЛЕНИЕ ЗАКАЗА =================

@login_required
def checkout(request):
    merge_session_to_db(request.user, request.session.get('cart', {}))
    request.session['cart'] = {}

    cart = get_client_cart(request.user)
    items = cart.items.select_related('drug').all()

    if not items:
        messages.error(request, 'Корзина пуста.')
        return redirect('pharmacy_catalog')

    profile = Profiles.objects.get_or_create(users_data=request.user)[0]
    client = Clients.objects.get_or_create(profile=profile)[0]

    cart_items = []
    subtotal = 0
    prescriptions = {}
    for item in items:
        drug = item.drug
        if stock_of(drug) < item.quantity:
            messages.error(request, f'Товара "{drug.name}" не хватает на складе.')
            return redirect('cart_view')
        if drug.prescription_required:
            rx = find_valid_prescription(client, drug)
            if rx is None:
                messages.error(request, f'Для препарата "{drug.name}" нужен действующий рецепт врача клиники. '
                                        'Запишитесь на приём, чтобы получить рецепт.')
                return redirect('cart_view')
            prescriptions[drug.id] = rx
        line = drug.price * item.quantity
        subtotal += line
        cart_items.append({'drug': drug, 'qty': item.quantity, 'subtotal': line})

    promo_code = (request.POST.get('promo_code') or request.GET.get('promo_code') or '').strip()
    pricing = PaymentService.preview(client, subtotal, promo_code)

    if request.method == 'POST':
        if promo_code and pricing.promo_error:
            messages.error(request, pricing.promo_error)
        else:
            payment_method = request.POST.get('payment_method', 'card')
            pharmacist = None
            try:
                with transaction.atomic():
                    order = Orders.objects.create(
                        client=client, pharmacist=None, order_date=timezone.now(),
                        total_amount=subtotal, order_status='pending')

                    for ci in cart_items:
                        drug, qty = ci['drug'], ci['qty']
                        OrderDrugs.objects.create(
                            order=order, drug=drug, quantity=qty,
                            unit_price=drug.price, subtotal=drug.price * qty)
                        deduct_stock(drug, qty, order, pharmacist)
                        rx = prescriptions.get(drug.id)
                        if rx:
                            rx.is_used = True
                            rx.save(update_fields=['is_used'])

                    PaymentService.pay(
                        request, client=client, order=order, subtotal=subtotal,
                        payment_method=payment_method, promo_code=promo_code,
                        log_text=f'Оформил и оплатил заказ #{order.id}',
                        log_model='Orders', log_id=order.id)
            except InsufficientStock as e:
                messages.error(request, str(e))
                return redirect('cart_view')

            cart.items.all().delete()
            messages.success(request, 'Оплата прошла успешно! Заказ сформирован, чек отправлен на почту.')
            return redirect('order_success', order_id=order.id)

    return render(request, 'pharmacy/checkout.html', {
        'cart_items': cart_items,
        'total_price': pricing.final_amount,
        'subtotal': pricing.subtotal,
        'pricing': pricing,
        'promo_code': promo_code,
    })


@login_required
def order_success(request, order_id):
    order = get_object_or_404(Orders, id=order_id, client__profile__users_data=request.user)
    return render(request, 'pharmacy/order_success.html', {'order': order})


# ================= ИНВЕНТАРИЗАЦИЯ (для фармацевта) =================

@login_required
def inventory_list(request):
    if not _is_pharmacist(request.user):
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")

    # контроль срока годности: статусы + оповещения за 3 месяца
    refresh_inventory_status()
    notify_expiring_batches()

    items = Inventory.objects.select_related('drug', 'pharmacist').all()
    movements = StockMovement.objects.select_related('drug', 'pharmacist').all()[:10]

    drugs_on_stock = Inventory.objects.values_list('drug_id', flat=True)
    drugs_without_stock = Drugs.objects.exclude(id__in=drugs_on_stock)

    return render(request, 'pharmacy/inventory.html', {
        'items': items,
        'movements': movements,
        'drugs_without_stock': drugs_without_stock,
    })


@login_required
def stock_add_new(request):
    if not _is_pharmacist(request.user):
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")

    if request.method == 'POST':
        drug_id = request.POST.get('drug')
        batch_number = request.POST.get('batch_number')
        expiry_date = request.POST.get('expiry_date')
        quantity = _parse_qty(request.POST.get('quantity'))
        reason = request.POST.get('reason', 'Первичный приход')

        if not drug_id or not batch_number or not expiry_date or quantity <= 0:
            messages.error(request, 'Заполните все поля корректно.')
            return redirect('stock_add_new')

        drug = get_object_or_404(Drugs, id=drug_id)
        pharmacist = get_pharmacist(request.user)

        inventory = Inventory.objects.create(
            drug=drug, pharmacist=pharmacist, quantity=quantity,
            expiry_date=expiry_date, batch_number=batch_number, status='in_stock')
        StockMovement.objects.create(
            drug=drug, quantity=quantity, movement_type='incoming',
            pharmacist=pharmacist, inventory=inventory, reason=reason)
        refresh_inventory_status()

        log_action(request, f'Приход партии {batch_number}: «{drug.name}» × {quantity}',
                   'Inventory', inventory.id)
        messages.success(request, f'Новая партия товара "{drug.name}" успешно добавлена на склад ({quantity} шт.).')
        return redirect('pharmacist_inventory')

    drugs_on_stock = Inventory.objects.values_list('drug_id', flat=True)
    drugs_without_stock = Drugs.objects.exclude(id__in=drugs_on_stock)
    all_drugs = Drugs.objects.all()
    preselected_drug_id = request.GET.get('drug_id')

    return render(request, 'pharmacy/stock_add_new.html', {
        'drugs_without_stock': drugs_without_stock,
        'all_drugs': all_drugs,
        'preselected_drug_id': preselected_drug_id,
        'today': timezone.localdate(),
    })


@login_required
def stock_delete(request, inventory_id):
    if not _is_pharmacist(request.user):
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")

    inventory = get_object_or_404(Inventory, id=inventory_id)

    # удалять можно только партию без продаж/списаний/корректировок
    blocked = StockMovement.objects.filter(inventory=inventory).exclude(movement_type='incoming').exists() \
        or WriteOff.objects.filter(inventory=inventory).exists()
    if blocked:
        messages.error(request, f'Партию "{inventory.batch_number}" нельзя удалить: по ней уже были операции '
                                'продажи или списания. Используйте списание.')
        return redirect('pharmacist_inventory')

    if request.method == 'POST':
        drug_name = inventory.drug.name
        batch = inventory.batch_number
        StockMovement.objects.filter(inventory=inventory).delete()
        inventory.delete()
        log_action(request, f'Удалил партию {batch} препарата «{drug_name}»', 'Inventory', inventory_id)
        messages.success(request, f'Партия "{batch}" препарата "{drug_name}" удалена.')
        return redirect('pharmacist_inventory')

    return render(request, 'pharmacy/stock_delete.html', {'inventory': inventory})


@login_required
def stock_incoming(request, inventory_id):
    if not _is_pharmacist(request.user):
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")

    inventory = get_object_or_404(Inventory, id=inventory_id)

    if request.method == 'POST':
        quantity = _parse_qty(request.POST.get('quantity'))
        if quantity <= 0:
            messages.error(request, 'Количество должно быть больше нуля.')
            return redirect('pharmacist_inventory')

        with transaction.atomic():
            inv = Inventory.objects.select_for_update().get(pk=inventory.pk)
            inv.quantity += quantity
            inv.save(update_fields=['quantity'])
            StockMovement.objects.create(
                drug=inv.drug, quantity=quantity, movement_type='incoming',
                pharmacist=get_pharmacist(request.user), inventory=inv,
                reason=request.POST.get('reason', ''))
        refresh_inventory_status()

        log_action(request, f'Приход {quantity} шт. «{inventory.drug.name}»', 'Inventory', inventory.id)
        messages.success(request, f'Приход {quantity} шт. товара "{inventory.drug.name}" успешно оформлен.')
        return redirect('pharmacist_inventory')

    return render(request, 'pharmacy/stock_incoming.html', {'inventory': inventory})


@login_required
def stock_write_off(request, inventory_id):
    """Списание партии. Формирует акт списания (WriteOff) + запись о движении."""
    if not _is_pharmacist(request.user):
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")

    inventory = get_object_or_404(Inventory, id=inventory_id)

    if request.method == 'POST':
        quantity = _parse_qty(request.POST.get('quantity'))
        reason_text = request.POST.get('reason', '').strip()
        reason_type = request.POST.get('reason_type', '')
        valid_types = {k for k, _ in WriteOff.REASON_CHOICES}
        if reason_type not in valid_types:
            reason_type = 'expired' if inventory.expiry_date < timezone.localdate() else 'other'

        if quantity <= 0 or quantity > inventory.quantity:
            messages.error(request, 'Введите корректное количество (не больше остатка).')
            return redirect('pharmacist_inventory')

        pharmacist = get_pharmacist(request.user)
        with transaction.atomic():
            inv = Inventory.objects.select_for_update().get(pk=inventory.pk)
            if quantity > inv.quantity:
                messages.error(request, 'Остаток изменился. Повторите операцию.')
                return redirect('pharmacist_inventory')
            inv.quantity -= quantity
            inv.save(update_fields=['quantity'])

            act = WriteOff.objects.create(
                drug=inv.drug, pharmacist=pharmacist, quantity=quantity, reason=reason_type,
                writeoff_date=timezone.localdate(), notes=reason_text, inventory=inv)
            StockMovement.objects.create(
                drug=inv.drug, quantity=quantity, movement_type='write_off',
                pharmacist=pharmacist, inventory=inv,
                reason=f'Акт списания №{act.id}: {act.get_reason_display()}. {reason_text}')
        refresh_inventory_status()

        log_action(request, f'Акт списания №{act.id}: «{inventory.drug.name}» × {quantity} '
                            f'({act.get_reason_display()})', 'WriteOff', act.id)
        messages.success(request, f'Списание {quantity} шт. товара "{inventory.drug.name}" оформлено. '
                                  f'Сформирован акт №{act.id}.')
        return redirect('writeoff_act', writeoff_id=act.id)

    return render(request, 'pharmacy/stock_write_off.html', {
        'inventory': inventory,
        'reason_choices': WriteOff.REASON_CHOICES,
        'is_expired': inventory.expiry_date < timezone.localdate(),
    })


@login_required
def writeoff_act(request, writeoff_id):
    """Печатная форма акта списания."""
    if not _is_pharmacist(request.user):
        return HttpResponseForbidden("Доступ запрещен. Вы не фармацевт.")
    act = get_object_or_404(WriteOff.objects.select_related('drug', 'pharmacist__profile', 'inventory'),
                            id=writeoff_id)
    return render(request, 'pharmacy/writeoff_act.html', {'act': act})
