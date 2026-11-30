from django.contrib import admin
from .models import Doctors, Services, Appointments, MedicalRecords, Prescriptions

# Рейтинговая система
from .models import Reviews

@admin.register(Doctors)
class DoctorsAdmin(admin.ModelAdmin):
    list_display = ('profile', 'specialization', 'experience', 'price')
    search_fields = ('profile__second_name', 'specialization')

@admin.register(Services)
class ServicesAdmin(admin.ModelAdmin):
    list_display = ('name', 'price')

@admin.register(Appointments)
class AppointmentsAdmin(admin.ModelAdmin):
    list_display = ('patient', 'doctor', 'appointment_date', 'status')
    list_filter = ('status', 'appointment_date')

@admin.register(MedicalRecords)
class MedicalRecordsAdmin(admin.ModelAdmin):
    list_display = ('appointment', 'diagnosis', 'created_at')

@admin.register(Prescriptions)
class PrescriptionsAdmin(admin.ModelAdmin):
    list_display = ('record', 'drug', 'dosage', 'issued_date')



@admin.register(Reviews)
class ReviewsAdmin(admin.ModelAdmin):
    list_display = ('doctor', 'client', 'rating', 'created_at', 'is_published')
    list_filter = ('rating', 'is_published')
    search_fields = ('doctor__profile__second_name', 'client__profile__second_name')