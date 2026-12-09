"""Отправка электронного чека на e-mail клиента."""
import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

PAYMENT_LABELS = {'card': 'Банковская карта', 'cash': 'Наличные', 'sbp': 'СБП'}


def build_receipt_text(invoice, order, bonus_accrued):
    lines = [f'Чек № {invoice.id} к заказу № {order.id}',
             f'Дата: {invoice.issue_date:%d.%m.%Y}',
             f'Способ оплаты: {PAYMENT_LABELS.get(invoice.payment_method, invoice.payment_method)}', '', 'Состав:']
    for it in order.items.select_related('drug'):
        lines.append(f'  • {it.drug.name} ({it.drug.dosage}) × {it.quantity} = {it.subtotal} ₽')
    for it in order.orderservices_set.all():
        lines.append(f'  • {it.service_name} × {it.quantity} = {it.subtotal} ₽')
    lines.append('')
    if invoice.discount_amount:
        lines.append(f'Скидка: −{invoice.discount_amount} ₽')
    lines.append(f'ИТОГО оплачено: {invoice.final_amount} ₽')
    if bonus_accrued:
        lines.append(f'Начислено бонусов: {bonus_accrued}')
    lines += ['', 'Спасибо, что выбираете «ВетКлиник»!']
    return '\n'.join(lines)


def send_receipt(invoice_id, bonus_accrued):
    """Вызывается через transaction.on_commit: ошибки почты не ломают оплату."""
    from invoices.models import Invoices
    try:
        invoice = Invoices.objects.select_related(
            'order__client__profile__users_data').get(pk=invoice_id)
        order = invoice.order
        user = order.client.profile.users_data
        send_mail(
            subject=f'Чек № {invoice.id} — ВетКлиник',
            message=build_receipt_text(invoice, order, bonus_accrued),
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception('Не удалось отправить чек (invoice=%s)', invoice_id)
