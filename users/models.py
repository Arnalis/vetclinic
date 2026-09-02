from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
# Create your models here.
# Кастомная модель пользователей с полями из БД 


# Менеджер для создания пользователей
class UsersDataManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email обязателен')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)  # Автоматически хэширует пароль
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('role', 'admin')
        return self.create_user(email, password, **extra_fields)

class UsersData(AbstractBaseUser, PermissionsMixin):
    ROLE_CHOICES = [
        ('client', 'Клиент'),
        ('admin', 'Администратор'),
        ('doctor', 'Врач'),
        ('pharmacist', 'Фармацевт'),
    ]
    
    # Обратите внимание: поле называется 'password', но в БД оно будет 'password_hash'
    email = models.CharField(max_length=254, unique=True, db_column='email') # 254 - стандарт для email
    password = models.CharField(max_length=128, db_column='password_hash') 
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='client')
    created_at = models.DateTimeField(auto_now_add=True, db_column='created_at')
    is_active = models.BooleanField(default=True, db_column='is_active')
    
    # Обязательное поле для админки Django
    is_staff = models.BooleanField(default=False)

    objects = UsersDataManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['role']

    class Meta:
        db_table = 'Users_Data'
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    def __str__(self):
        return self.email


class Profiles(models.Model):
    users_data = models.OneToOneField(UsersData, on_delete=models.CASCADE, db_column='id_users_data')
    first_name = models.CharField(max_length=50)
    second_name = models.CharField(max_length=50)
    middle_name = models.CharField(max_length=50, blank=True, null=True)
    birth_date = models.DateField(null=True, blank=True)

    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True, verbose_name='Фото')
    phone = models.CharField(max_length=20, blank=True, null=True, verbose_name='Телефон')


    class Meta:
        db_table = 'Profiles'


class Notifications(models.Model):
    TYPE_CHOICES = [
        ('expiry', 'Истечение срока'),
        ('appointment', 'Напоминание о приёме'),
        ('system', 'Системное')
    ]
    users_data = models.ForeignKey(UsersData, on_delete=models.CASCADE, db_column='id_users_data')
    title = models.CharField(max_length=100)
    message = models.TextField()
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'Notifications'