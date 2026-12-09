from django.db import models
from users.models import Profiles

# Create your models here.
class Pharmacists(models.Model):
    profile = models.OneToOneField(Profiles, on_delete=models.CASCADE, db_column='id_profile')
    license_number = models.CharField(max_length=25)
    qualification = models.CharField(max_length=50)
    education = models.TextField(blank=True, null=True)
    experience = models.IntegerField()

    class Meta:
        db_table = 'Pharmacists'

    def __str__(self):
        return f'Фармацевт {self.profile}'

class Drugs(models.Model):
    name = models.CharField(max_length=100)
    manufacture = models.CharField(max_length=50)
    form = models.CharField(max_length=50)
    dosage = models.CharField(max_length=50)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    prescription_required = models.BooleanField()
    description = models.TextField()
    shelf_life = models.IntegerField()  # в месяцах
    image = models.ImageField(upload_to='drugs/', blank=True, null=True, verbose_name='Изображение')

    class Meta:
        db_table = 'Drugs'

    def __str__(self):
        return f'{self.name} ({self.dosage})'

class Inventory(models.Model):
    STATUS_CHOICES = [
        ('in_stock', 'В наличии'),
        ('low_stock', 'Мало'),
        ('expired', 'Просрочен'),
    ]
    drug = models.ForeignKey(Drugs, on_delete=models.CASCADE, db_column='id_drug')
    pharmacist = models.ForeignKey(Pharmacists, on_delete=models.SET_NULL, null=True, blank=True, db_column='id_pharmacist')
    quantity = models.IntegerField()
    expiry_date = models.DateField()
    batch_number = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)

    class Meta:
        db_table = 'Inventory'

    def __str__(self):
        return f'{self.drug} (партия {self.batch_number})'

class WriteOff(models.Model):
    REASON_CHOICES = [
        ('expired', 'Просрочен'),
        ('damaged', 'Повреждён'),
        ('other', 'Другое'),
    ]
    drug = models.ForeignKey(Drugs, on_delete=models.CASCADE, db_column='id_drug')
    pharmacist = models.ForeignKey(Pharmacists, on_delete=models.SET_NULL, null=True, blank=True, db_column='id_pharmacist')
    quantity = models.IntegerField()
    reason = models.CharField(max_length=20, choices=REASON_CHOICES)
    writeoff_date = models.DateField()
    notes = models.TextField(blank=True, null=True)
    inventory = models.ForeignKey('Inventory', on_delete=models.SET_NULL, null=True, blank=True,
                                  verbose_name='Партия')

    class Meta:
        db_table = 'Write_Off'

class StockMovement(models.Model):
    MOVEMENT_TYPE_CHOICES = [
        ('incoming', 'Приход'),
        ('sale', 'Продажа'),
        ('write_off', 'Списание'),
        ('adjustment', 'Корректировка'),
    ]
    drug = models.ForeignKey(Drugs, on_delete=models.CASCADE, verbose_name='Препарат')
    quantity = models.IntegerField(verbose_name='Количество')
    movement_type = models.CharField(max_length=20, choices=MOVEMENT_TYPE_CHOICES)
    # Ответственный сотрудник
    pharmacist = models.ForeignKey(Pharmacists, on_delete=models.SET_NULL, null=True, blank=True)
    # Привязка к конкретной записи на складе (какая партия)
    inventory = models.ForeignKey(Inventory, on_delete=models.SET_NULL, null=True, blank=True)
    reason = models.TextField(blank=True, null=True, verbose_name='Причина')
    order = models.ForeignKey('orders.Orders', on_delete=models.SET_NULL, null=True, blank=True,
                              verbose_name='Заказ')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'Stock_Movements'
        ordering = ['-created_at']  # Сначала новые операции

