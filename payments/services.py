"""
PaymentService — компонент «Сервис оплаты» (диаграмма компонентов).

Связывает три внутренних компонента:
  * Счета (Invoices, AppliedDiscounts)
  * Расчёт скидок (discounts.engine.DiscountEngine)
  * Бонусы (Clients.bonus_balance, LoyaltyTransactions)
и пишет событие в журнал аудита (logs).
"""
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from discounts.engine import DiscountEngine, Pricing
from invoices.models import Invoices, AppliedDiscounts, LoyaltyTransactions
from logs.utils import log_action
from .receipts import send_receipt

BONUS_PERCENT = Decimal('3')                       # 3 % от оплаченной суммы
LEVEL_THRESHOLDS = [('gold', Decimal('30000')),    # total_spent -> уровень лояльности
                    ('silver', Decimal('10000'))]


class PaymentService:

    @staticmethod
    def preview(client, subtotal, promo_code=None) -> Pricing:
        """Расчёт для показа пользователю (ничего не сохраняет)."""
        return DiscountEngine.calculate(client, subtotal, promo_code)

    @classmethod
    @transaction.atomic
    def pay(cls, request, *, client, order, subtotal, payment_method,
            promo_code=None, log_text=None, log_model='Orders', log_id=None):
        """
        1) считает скидку, 2) создаёт оплаченный счёт, 3) фиксирует применённую скидку,
        4) начисляет бонусы и обновляет статистику клиента, 5) пишет аудит,
        6) после коммита отправляет чек на e-mail.
        Возвращает (invoice, pricing, bonus).
        """
        pricing = DiscountEngine.calculate(client, subtotal, promo_code)
        today = timezone.localdate()

        order.total_amount = pricing.final_amount
        order.save(update_fields=['total_amount'])

        invoice = Invoices.objects.create(
            order=order,
            discount_amount=pricing.discount_amount,
            final_amount=pricing.final_amount,
            issue_date=today, paid_date=today,
            status='paid', payment_method=payment_method,
        )

        if pricing.applied:
            a = pricing.applied
            AppliedDiscounts.objects.create(
                invoice=invoice, rule=a.rule, promo=a.promo,
                discount_type=a.discount_type, description=a.description,
                discount_percent=a.percent, discount_amount=a.amount,
            )
            if a.promo:
                type(a.promo).objects.filter(pk=a.promo.pk).update(used_count=F('used_count') + 1)

        bonus = (pricing.final_amount * BONUS_PERCENT / 100).quantize(Decimal('0.01'), ROUND_HALF_UP)
        client.refresh_from_db()
        client.total_spent += pricing.final_amount
        client.visit_count += 1
        client.bonus_balance += bonus
        client.loyalty_level = cls._level_for(client.total_spent)
        client.save(update_fields=['total_spent', 'visit_count', 'bonus_balance', 'loyalty_level'])
        if bonus > 0:
            LoyaltyTransactions.objects.create(
                client=client, invoice=invoice, transaction_type='accrual', amount=bonus,
                description=f'Начисление {BONUS_PERCENT}% за оплату по счёту №{invoice.id}')

        log_action(request,
                   log_text or f'Оплата заказа #{order.id} на сумму {pricing.final_amount} ₽',
                   log_model, log_id or order.id)

        transaction.on_commit(lambda: send_receipt(invoice.id, bonus))
        return invoice, pricing, bonus

    @staticmethod
    def _level_for(total_spent):
        for level, threshold in LEVEL_THRESHOLDS:
            if total_spent >= threshold:
                return level
        return 'regular'
