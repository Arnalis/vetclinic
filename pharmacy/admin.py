from django.contrib import admin
from .models import Pharmacists, Drugs, Inventory, WriteOff

@admin.register(Pharmacists)
class PharmacistsAdmin(admin.ModelAdmin):
    list_display = ('profile', 'license_number', 'qualification')

@admin.register(Drugs)
class DrugsAdmin(admin.ModelAdmin):
    list_display = ('name', 'price', 'prescription_required', 'shelf_life')
    search_fields = ('name',)

@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):
    list_display = ('drug', 'quantity', 'expiry_date', 'batch_number', 'status')
    list_filter = ('status', 'expiry_date')

@admin.register(WriteOff)
class WriteOffAdmin(admin.ModelAdmin):
    list_display = ('drug', 'quantity', 'reason', 'writeoff_date')