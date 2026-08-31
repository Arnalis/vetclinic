from django.db import models
from users.models import Profiles

# Create your models here.
class Clients(models.Model):
    profile = models.OneToOneField(Profiles, on_delete=models.CASCADE, db_column='id_profile')
    preferred_contact = models.CharField(max_length=30)
    notes = models.TextField(blank=True, null=True)
    total_spent = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    visit_count = models.IntegerField(default=0)
    loyalty_level = models.CharField(max_length=30, default='regular')
    bonus_balance = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    class Meta:
        db_table = 'Clients'

class Patients(models.Model):
    SPECIES_CHOICES = [
        ('cat', 'Кошка'),
        ('dog', 'Собака'),
        ('parrot', 'Попугай'),
        ('other', 'Другое'),
    ]
    SEX_CHOICES = [
        ('M', 'Мужской'),
        ('F', 'Женский'),
        ('H', 'Гермафродит'),
        ('U', 'Неизвестно'),
        ('N', 'Не указан'),
    ]
    client = models.ForeignKey(Clients, on_delete=models.CASCADE, db_column='id_client')
    name = models.CharField(max_length=50)
    species = models.CharField(max_length=50, choices=SPECIES_CHOICES)
    breed = models.CharField(max_length=50)
    birth_date = models.DateField()
    weight = models.DecimalField(max_digits=5, decimal_places=3)
    color = models.CharField(max_length=50)
    medical_notes = models.TextField(blank=True, null=True)
    sex = models.CharField(max_length=1, choices=SEX_CHOICES)

    photo = models.ImageField(upload_to='patients/', blank=True, null=True, verbose_name='Фото питомца')


    class Meta:
        db_table = 'Patients'

    def __str__(self):
        return f'{self.name}'
        # ({self.species}) 
        
        # Например: "Бобик (dog)" или просто f'{self.name}'


