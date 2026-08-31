from django.contrib import admin
from .models import Orders, OrderDrugs, OrderServices

@admin.register(Orders)
class OrdersAdmin(admin.ModelAdmin):
    list_display = ('id', 'client', 'order_date', 'total_amount', 'order_status')
    list_filter = ('order_status',)

admin.site.register(OrderDrugs)
admin.site.register(OrderServices)