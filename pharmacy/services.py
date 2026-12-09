"""Складская логика: остатки по партиям (FEFO), сроки годности, оповещения, рецепты."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from users.models import UsersData, Notifications
from .models import Inventory, StockMovement, Pharmacists

EXPIRY_WARNING_DAYS = 90        # оповещение за 3 месяца до окончания срока годности
LOW_STOCK_THRESHOLD = 5         # партия считается «Мало», если осталось <= 5 шт.
PRESCRIPTION_VALID_DAYS = 60    # срок действия рецепта


class InsufficientStock(Exception):
    pass


def get_pharmacist(user):
    """Профиль фармацевта текущего пользователя (или None, например у суперпользователя)."""
    return Pharmacists.objects.filter(profile__users_data=user).first()


# ---------- остатки ----------

def valid_batches(drug):
    """Непросроченные партии с остатком, сначала с ближайшим сроком (FEFO)."""
    return Inventory.objects.filter(
        drug=drug, quantity__gt=0, expiry_date__gte=timezone.localdate()
    ).order_by('expiry_date', 'id')


def stock_of(drug):
    return valid_batches(drug).aggregate(total=Sum('quantity'))['total'] or 0


@transaction.atomic
def deduct_stock(drug, qty, order, pharmacist=None):
    """Списывает qty по партиям FEFO. Блокирует строки (защита от гонок)."""
    batches = list(valid_batches(drug).select_for_update())
    if sum(b.quantity for b in batches) < qty:
        raise InsufficientStock(f'Товара «{drug.name}» не хватает на складе.')
    left = qty
    for b in batches:
        if left <= 0:
            break
        take = min(b.quantity, left)
        b.quantity -= take
        b.save(update_fields=['quantity'])
        StockMovement.objects.create(
            drug=drug, quantity=take, movement_type='sale', pharmacist=pharmacist,
            inventory=b, order=order, reason=f'Продажа по заказу #{order.id}')
        left -= take


@transaction.atomic
def restore_stock_for_order(order, pharmacist=None):
    """Возврат товара на склад при отмене заказа (один раз)."""
    if StockMovement.objects.filter(order=order, movement_type='adjustment').exists():
        return 0
    restored = 0
    for m in StockMovement.objects.filter(order=order, movement_type='sale').select_related('inventory'):
        if m.inventory_id:
            inv = Inventory.objects.select_for_update().get(pk=m.inventory_id)
            inv.quantity += m.quantity
            inv.save(update_fields=['quantity'])
        StockMovement.objects.create(
            drug=m.drug, quantity=m.quantity, movement_type='adjustment', pharmacist=pharmacist,
            inventory=m.inventory, order=order, reason=f'Возврат по отменённому заказу #{order.id}')
        restored += m.quantity
    return restored


# ---------- статусы и сроки годности ----------

def refresh_inventory_status():
    """Автоматически выставляет статусы партий: expired / low_stock / in_stock."""
    today = timezone.localdate()
    Inventory.objects.filter(expiry_date__lt=today).exclude(status='expired').update(status='expired')
    live = Inventory.objects.filter(expiry_date__gte=today)
    live.filter(quantity__lte=LOW_STOCK_THRESHOLD).exclude(status='low_stock').update(status='low_stock')
    live.filter(quantity__gt=LOW_STOCK_THRESHOLD).exclude(status='in_stock').update(status='in_stock')


def _recipients():
    return UsersData.objects.filter(is_active=True, role__in=['pharmacist']).distinct()


def notify_expiring_batches():
    """
    Создаёт уведомления фармацевтам:
      * за EXPIRY_WARNING_DAYS (3 месяца) до окончания срока годности партии;
      * о партиях с остатком, срок годности которых уже истёк (нужен акт списания).
    Дубликаты не создаются (ключ [inv#ID] в тексте).
    """
    today = timezone.localdate()
    horizon = today + timedelta(days=EXPIRY_WARNING_DAYS)
    created = 0
    users = list(_recipients())

    def push(inv, key, title, message):
        nonlocal created
        for u in users:
            marker = f'[{key}]'
            if Notifications.objects.filter(users_data=u, type='expiry', message__contains=marker).exists():
                continue
            Notifications.objects.create(users_data=u, title=title, type='expiry',
                                         message=f'{message} {marker}')
            created += 1

    soon = Inventory.objects.filter(quantity__gt=0, expiry_date__gte=today,
                                    expiry_date__lte=horizon).select_related('drug')
    for inv in soon:
        days = (inv.expiry_date - today).days
        push(inv, f'inv#{inv.id}', 'Истекает срок годности',
             f'Препарат «{inv.drug.name}», партия {inv.batch_number}: срок годности до '
             f'{inv.expiry_date:%d.%m.%Y} (осталось {days} дн.), остаток {inv.quantity} шт.')

    expired = Inventory.objects.filter(quantity__gt=0, expiry_date__lt=today).select_related('drug')
    for inv in expired:
        push(inv, f'inv#{inv.id}:expired', 'Срок годности истёк',
             f'Препарат «{inv.drug.name}», партия {inv.batch_number} просрочена '
             f'({inv.expiry_date:%d.%m.%Y}), остаток {inv.quantity} шт. Оформите акт списания.')
    return created


# ---------- рецепты ----------

def find_valid_prescription(client, drug):
    from appointments.models import Prescriptions
    since = timezone.localdate() - timedelta(days=PRESCRIPTION_VALID_DAYS)
    return Prescriptions.objects.filter(
        drug=drug, is_used=False, issued_date__gte=since,
        record__appointment__patient__client=client,
    ).order_by('issued_date').first()
