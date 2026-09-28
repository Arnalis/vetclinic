from decimal import Decimal
from datetime import date
from .models import DiscountRules, PromoCodes
from orders.models import Orders


def get_applicable_discounts(client, cart_total, promo_code=None):
    """
    Возвращает список применимых скидок для клиента.
    client — объект Clients
    cart_total — сумма корзины (Decimal)
    promo_code — введённый промокод (строка или None)
    """
    today = date.today()
    applied = []
    
    # Получаем все активные правила
    rules = DiscountRules.objects.filter(is_active=True).order_by('priority')
    
    for rule in rules:
        # Проверка срока действия правила
        if rule.valid_from and rule.valid_from > today:
            continue
        if rule.valid_until and rule.valid_until < today:
            continue
        
        # Проверка минимальной суммы заказа
        if cart_total < rule.min_order_amount:
            continue
        
        # Проверка минимального количества визитов
        if client.visit_count < rule.min_visit_count:
            continue
        
        # Проверка требуемого уровня лояльности
        if rule.required_level and rule.required_level != 'regular':
            if client.loyalty_level != rule.required_level:
                continue
        
        # Специальная логика для дня рождения
        if rule.rule_type == 'birthday':
            profile = client.profile
            if not profile.birth_date:
                continue
            # Скидка действует ±7 дней от дня рождения
            bd = profile.birth_date.replace(year=today.year)
            if abs((bd - today).days) > 7:
                continue
        
        # Если правило подходит, рассчитываем скидку
        if rule.discount_type == 'percentage':
            amount = cart_total * (rule.discount_value / Decimal('100'))
        else:  # fixed
            amount = rule.discount_value
        
        applied.append({
            'rule': rule,
            'promo': None,
            'name': rule.rule_name,
            'type': rule.discount_type,
            'percent': rule.discount_value if rule.discount_type == 'percentage' else None,
            'amount': amount,
        })
    
    # Обработка промокода
    if promo_code:
        try:
            promo = PromoCodes.objects.get(code__iexact=promo_code, is_active=True)
            
            # Проверки промокода
            if promo.expiry_date and promo.expiry_date < today:
                return applied, 'Промокод истёк.'
            if promo.usage_limit and promo.used_count >= promo.usage_limit:
                return applied, 'Лимит использований промокода исчерпан.'
            
            # Проверка, не использовал ли уже этот клиент промокод
            already_used = Orders.objects.filter(
                client=client,
                invoices__applieddiscounts__promo=promo
            ).exists()
            if already_used:
                return applied, 'Вы уже использовали этот промокод.'
            
            rule = promo.rule
            if cart_total < rule.min_order_amount:
                return applied, f'Минимальная сумма заказа для промокода — {rule.min_order_amount} ₽.'
            
            if rule.discount_type == 'percentage':
                amount = cart_total * (rule.discount_value / Decimal('100'))
            else:
                amount = rule.discount_value
            
            applied.append({
                'rule': rule,
                'promo': promo,
                'name': f'Промокод {promo.code}',
                'type': rule.discount_type,
                'percent': rule.discount_value if rule.discount_type == 'percentage' else None,
                'amount': amount,
            })
        except PromoCodes.DoesNotExist:
            return applied, 'Промокод не найден.'
    
    # Сортируем по приоритету
    applied.sort(key=lambda x: x['rule'].priority)
    return applied, None


def calculate_total(cart_total, discounts):
    """Считает итоговую сумму с учётом скидок (скидки НЕ суммируются выше 50% от суммы)"""
    total_discount = sum(d['amount'] for d in discounts)
    max_discount = cart_total * Decimal('0.5')  # не более 50%
    if total_discount > max_discount:
        total_discount = max_discount
    return cart_total - total_discount, total_discount


def apply_discounts_to_invoice(invoice, discounts):
    """Сохраняет применённые скидки в БД через AppliedDiscounts"""
    from invoices.models import AppliedDiscounts
    
    for d in discounts:
        AppliedDiscounts.objects.create(
            invoice=invoice,
            rule=d['rule'],
            promo=d['promo'],
            discount_type=d['rule'].rule_type,
            description=d['name'],
            discount_percent=d['percent'],
            discount_amount=d['amount'],
        )
        # Обновляем счётчик использований промокода
        if d['promo']:
            d['promo'].used_count += 1
            d['promo'].save()


def award_bonuses(client, order_total):
    """Начисляет 5% бонусов клиенту от суммы оплаченного заказа"""
    bonus = order_total * Decimal('0.05')
    client.bonus_balance += bonus
    client.total_spent += order_total
    client.visit_count += 1
    client.save()
    return bonus