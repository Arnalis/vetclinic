from django.db import models
from users.models import UsersData

class AuditLog(models.Model):
    user = models.ForeignKey(UsersData, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Пользователь')
    action = models.CharField(max_length=255, verbose_name='Действие')  # Например: "Создал питомца", "Сменил статус заказа"
    model_name = models.CharField(max_length=100, blank=True, null=True, verbose_name='Модель')  # Какую таблицу трогал
    object_id = models.PositiveIntegerField(blank=True, null=True, verbose_name='ID объекта')
    timestamp = models.DateTimeField(auto_now_add=True, verbose_name='Дата и время')
    ip_address = models.GenericIPAddressField(blank=True, null=True, verbose_name='IP адрес')

    class Meta:
        db_table = 'Audit_Log'  # Или просто logs_auditlog
        verbose_name = 'Журнал аудита'
        verbose_name_plural = 'Журналы аудита'
        ordering = ['-timestamp']

    def __str__(self):
        return f'{self.timestamp} - {self.user} - {self.action}'

# Create your models here.
