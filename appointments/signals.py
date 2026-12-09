"""
Уведомления по переходам состояний приёма (диаграмма состояний):
  создан             -> уведомление врачу
  cancelled/no_show  -> уведомление клиенту и врачу
  pending_payment    -> уведомление клиенту + письмо «приём завершён, к оплате»
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver

from users.models import Notifications
from .models import Appointments

logger = logging.getLogger(__name__)


@receiver(pre_save, sender=Appointments)
def remember_old_state(sender, instance, **kwargs):
    instance._old_status = instance._old_payment = None
    if instance.pk:
        old = Appointments.objects.filter(pk=instance.pk).values('status', 'payment_status').first()
        if old:
            instance._old_status = old['status']
            instance._old_payment = old['payment_status']


def _notify(user, title, message):
    Notifications.objects.create(users_data=user, title=title, message=message, type='appointment')


def _send_payment_email(appointment_id):
    try:
        apt = Appointments.objects.select_related(
            'doctor__profile', 'patient__client__profile__users_data').get(pk=appointment_id)
        send_mail(
            subject='Приём завершён — к оплате',
            message=(f'Приём питомца «{apt.patient.name}» у врача {apt.doctor.profile.second_name} завершён.\n'
                     f'К оплате: {apt.service_price} ₽.\n'
                     'Оплатить можно в личном кабинете, раздел «Мои приёмы». '
                     'Чек придёт на почту после оплаты.'),
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
            recipient_list=[apt.patient.client.profile.users_data.email],
        )
    except Exception:
        logger.exception('Не удалось отправить письмо об оплате приёма %s', appointment_id)


@receiver(post_save, sender=Appointments)
def appointment_events(sender, instance, created, **kwargs):
    doctor_user = instance.doctor.profile.users_data
    client_user = instance.patient.client.profile.users_data
    when = f'{instance.appointment_date:%d.%m.%Y} {instance.appointment_time or ""}'.strip()

    if created:
        _notify(doctor_user, 'Новая запись на приём',
                f'Питомец «{instance.patient.name}», {when}. Причина: {instance.reason}')
        return

    old_status = getattr(instance, '_old_status', None)
    old_payment = getattr(instance, '_old_payment', None)

    if instance.status != old_status:
        if instance.status == 'cancelled':
            reason = instance.cancel_reason or 'не указана'
            for u in (client_user, doctor_user):
                _notify(u, 'Запись отменена', f'Приём {when} отменён. Причина: {reason}')
        elif instance.status == 'no_show':
            for u in (client_user, doctor_user):
                _notify(u, 'Неявка на приём',
                        f'Приём {when} (питомец «{instance.patient.name}») отмечен как неявка.')

    if instance.payment_status == 'pending_payment' and old_payment != 'pending_payment':
        _notify(client_user, 'Приём завершён',
                f'Оплатите приём у {instance.doctor.profile.second_name}. Сумма: {instance.service_price} ₽')
        transaction.on_commit(lambda: _send_payment_email(instance.pk))
