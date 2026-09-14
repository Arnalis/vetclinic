# в appointments/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Appointments
from users.models import Notifications

@receiver(post_save, sender=Appointments)
def notify_payment_status(sender, instance, created, **kwargs):
    if not created and instance.payment_status == 'pending_payment':
        # Создаём уведомление пользователю
        Notifications.objects.create(
            users_data=instance.patient.client.profile.users_data,
            title='Приём завершён',
            message=f'Пожалуйста, оплатите приём у {instance.doctor.profile.second_name}. Сумма: {instance.service_price} ₽',
            type='system'
        )