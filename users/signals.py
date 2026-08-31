from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import UsersData, Profiles

# Создаем профиль автоматически при создании нового пользователя
@receiver(post_save, sender=UsersData)
def create_profile_for_user(sender, instance, created, **kwargs):
    if created:
        Profiles.objects.get_or_create(users_data=instance)