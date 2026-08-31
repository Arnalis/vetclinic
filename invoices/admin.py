from django.contrib import admin
from .models import Invoices, AppliedDiscounts, LoyaltyTransactions

@admin.register(Invoices)
class InvoicesAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'final_amount', 'status', 'issue_date', 'paid_date')
    list_filter = ('status',)

admin.site.register(AppliedDiscounts)
admin.site.register(LoyaltyTransactions)
