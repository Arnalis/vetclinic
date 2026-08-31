from django.contrib import admin
from .models import Clients, Patients

@admin.register(Clients)
class ClientsAdmin(admin.ModelAdmin):
    list_display = ('profile', 'preferred_contact', 'loyalty_level', 'bonus_balance', 'total_spent')
    search_fields = ('profile__second_name',)

@admin.register(Patients)
class PatientsAdmin(admin.ModelAdmin):
    list_display = ('name', 'species', 'breed', 'client', 'birth_date')
    list_filter = ('species',)