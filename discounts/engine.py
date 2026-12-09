"""
DiscountEngine — компонент «Расчёт скидок» (диаграмма компонентов).

Правила выбора:
  * учитываются активные правила (DiscountRules), попадающие в период действия;
  * правило подходит, если сумма >= min_order_amount, у клиента достаточно визитов
    (min_visit_count) и его уровень лояльности не ниже required_level;
  * rule_type == 'birthday'  -> только в день рождения владельца (Profiles.birth_date);
  * rule_type == 'promo'     -> только через промокод;
  * из всех подходящих применяется ОДНА, самая выгодная скидка (скидки не суммируются).
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from django.utils import timezone

from .models import DiscountRules, PromoCodes

CENT = Decimal('0.01')
LEVEL_RANK = {'regular': 0, 'silver': 1, 'gold': 2}


def _money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class AppliedDiscount:
    rule: DiscountRules
    promo: Optional[PromoCodes]
    discount_type: str
    description: str
    percent: Optional[Decimal]
    amount: Decimal


@dataclass
class Pricing:
    subtotal: Decimal
    discount_amount: Decimal
    final_amount: Decimal
    applied: Optional[AppliedDiscount] = None
    promo_error: Optional[str] = None


class DiscountEngine:

    @classmethod
    def calculate(cls, client, subtotal, promo_code=None, today=None) -> Pricing:
        subtotal = _money(subtotal)
        today = today or timezone.localdate()
        candidates = []

        # 1. Автоматические правила
        rules = DiscountRules.objects.filter(is_active=True).exclude(rule_type='promo')
        for rule in rules:
            if cls._eligible(rule, client, subtotal, today):
                candidates.append((rule, None))

        # 2. Промокод
        promo_error = None
        code = (promo_code or '').strip()
        if code:
            promo, promo_error = cls._check_promo(code, client, subtotal, today)
            if promo:
                candidates.append((promo.rule, promo))

        best = None
        for rule, promo in candidates:
            amount = cls._amount(rule, subtotal)
            if amount <= 0:
                continue
            key = (amount, rule.priority)
            if best is None or key > best[0]:
                best = (key, rule, promo, amount)

        if best is None:
            return Pricing(subtotal, Decimal('0.00'), subtotal, None, promo_error)

        _, rule, promo, amount = best
        percent = rule.discount_value if rule.discount_type == 'percentage' else None
        applied = AppliedDiscount(
            rule=rule, promo=promo, discount_type=rule.rule_type,
            description=rule.rule_name + (f' (промокод {promo.code})' if promo else ''),
            percent=percent, amount=amount,
        )
        return Pricing(subtotal, amount, subtotal - amount, applied, promo_error)

    # ------------------------------------------------------------------

    @staticmethod
    def _amount(rule, subtotal) -> Decimal:
        if rule.discount_type == 'percentage':
            amount = subtotal * rule.discount_value / Decimal(100)
        else:
            amount = Decimal(rule.discount_value)
        return min(_money(amount), subtotal)

    @staticmethod
    def _eligible(rule, client, subtotal, today) -> bool:
        if rule.valid_from and today < rule.valid_from:
            return False
        if rule.valid_until and today > rule.valid_until:
            return False
        if subtotal < rule.min_order_amount:
            return False
        if client.visit_count < rule.min_visit_count:
            return False
        if LEVEL_RANK.get(client.loyalty_level, 0) < LEVEL_RANK.get(rule.required_level, 0):
            return False
        if rule.rule_type == 'birthday':
            born = client.profile.birth_date
            if not born or (born.month, born.day) != (today.month, today.day):
                return False
        return True

    @classmethod
    def _check_promo(cls, code, client, subtotal, today):
        from invoices.models import AppliedDiscounts
        promo = PromoCodes.objects.select_related('rule').filter(code__iexact=code).first()
        if not promo or not promo.is_active:
            return None, 'Промокод не найден или не активен.'
        if promo.expiry_date and today > promo.expiry_date:
            return None, 'Срок действия промокода истёк.'
        if promo.usage_limit is not None and promo.used_count >= promo.usage_limit:
            return None, 'Лимит использований промокода исчерпан.'
        used_by_client = AppliedDiscounts.objects.filter(
            promo=promo, invoice__order__client=client).count()
        if used_by_client >= promo.per_user_limit:
            return None, 'Вы уже использовали этот промокод.'
        rule = promo.rule
        if not rule.is_active:
            return None, 'Промокод не найден или не активен.'
        if (rule.valid_from and today < rule.valid_from) or (rule.valid_until and today > rule.valid_until):
            return None, 'Срок действия промокода истёк.'
        if subtotal < rule.min_order_amount:
            return None, f'Промокод действует от суммы {rule.min_order_amount} ₽.'
        return promo, None
