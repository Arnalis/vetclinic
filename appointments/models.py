from django.db import models
from users.models import Profiles
from clients.models import Patients

# Create your models here.
class Doctors(models.Model):
    profile = models.OneToOneField(Profiles, on_delete=models.CASCADE, db_column='id_profile')
    specialization = models.CharField(max_length=50)
    license_number = models.CharField(max_length=25)
    qualification = models.CharField(max_length=50)
    education = models.TextField(blank=True, null=True)
    experience = models.IntegerField()
    photo = models.ImageField(upload_to='doctors/', blank=True, null=True, verbose_name='Фото')
    price = models.DecimalField(max_digits=8, decimal_places=2, default=0.00, verbose_name='Стоимость приёма')

    class Meta:
        db_table = 'Doctors'

    def __str__(self):
        return f'Д-р {self.profile}'

class Services(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField()
    price = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        db_table = 'Services'

    def __str__(self):
        return self.name

class Appointments(models.Model):
    STATUS_CHOICES = [
        ('scheduled', 'Запланирован'),
        ('in_progress', 'Идёт приём'),
        ('completed', 'Завершён'),
        ('cancelled', 'Отменён'),
        ('no_show', 'Неявка'),
    ]

    PAYMENT_STATUS_CHOICES = [
        ('unpaid', 'Не требует оплаты'),        # до завершения приёма
        ('pending_payment', 'Ожидает оплаты'),   # приём завершён, ждёт оплаты
        ('paid', 'Оплачено'),                     # клиент оплатил
    ]

    PAYMENT_METHOD_CHOICES = [
        ('card', 'Банковская карта'),
        ('cash', 'Наличные'),
        ('bank_transfer', 'Банковский перевод'),
    ]
    
    patient = models.ForeignKey(Patients, on_delete=models.CASCADE, db_column='id_patient')
    doctor = models.ForeignKey(Doctors, on_delete=models.CASCADE, db_column='id_doctor')
    appointment_date = models.DateField()

    appointment_time = models.TimeField(null=True, blank=True)
    duration = models.IntegerField(default=30, verbose_name='Длительность приёма (мин.)')

    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    reason = models.TextField()
    notes = models.TextField(blank=True, null=True)
    cancel_reason = models.TextField(blank=True, null=True, verbose_name='Причина отмены')

    service_price = models.DecimalField(
    max_digits=8, decimal_places=2, default=0.00,
    verbose_name='Стоимость услуги'
    )

    payment_status = models.CharField(
    max_length=20, choices=PAYMENT_STATUS_CHOICES,
    default='unpaid', verbose_name='Статус оплаты'
    )
    payment_method = models.CharField(
    max_length=20, choices=PAYMENT_METHOD_CHOICES,
    blank=True, null=True, verbose_name='Способ оплаты'
    )
    paid_at = models.DateTimeField(null=True, blank=True, verbose_name='Дата оплаты')

    

    class Meta:
        db_table = 'Appointments'

    def __str__(self):
        return f'Приём {self.patient} у {self.doctor} {self.appointment_date}'

class MedicalRecords(models.Model):
    appointment = models.OneToOneField(Appointments, on_delete=models.CASCADE, db_column='id_appointment')
    symptoms = models.TextField()
    diagnosis = models.TextField()
    treatment = models.TextField()
    recommendations = models.TextField()
    prescriptions = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'Medical_Records'

    def __str__(self):
        return f'Запись для {self.appointment.patient}'

class Prescriptions(models.Model):
    record = models.ForeignKey(MedicalRecords, on_delete=models.CASCADE, db_column='id_record', related_name='medical_record_references')
    drug = models.ForeignKey('pharmacy.Drugs', on_delete=models.CASCADE, db_column='id_drug')  # ссылка на Drugs из pharmacy
    dosage = models.CharField(max_length=50)
    frequency = models.CharField(max_length=50)
    duration = models.IntegerField()
    instructions = models.TextField()
    issued_date = models.DateField()
    is_used = models.BooleanField(default=False)

    class Meta:
        db_table = 'Prescriptions'


class Reviews(models.Model):
    RATING_CHOICES = [(i, str(i)) for i in range(1, 6)]

    doctor = models.ForeignKey(Doctors, on_delete=models.CASCADE, related_name='reviews', verbose_name='Врач')
    client = models.ForeignKey('clients.Clients', on_delete=models.CASCADE, verbose_name='Клиент')
    rating = models.PositiveSmallIntegerField(choices=RATING_CHOICES, verbose_name='Оценка')
    comment = models.TextField(blank=True, null=True, verbose_name='Комментарий')
    created_at = models.DateTimeField(auto_now_add=True)
    is_published = models.BooleanField(default=True)


    

    class Meta:
        db_table = 'Reviews'
        ordering = ['-created_at']
        unique_together = (('doctor', 'client'),)  # один клиент — один отзыв на врача

    def __str__(self):
        return f'{self.client} → {self.doctor}: {self.rating}★'


