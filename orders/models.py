from django.db import models
from django.utils import timezone
from clients.models import Clients
from pharmacy.models import Drugs, Pharmacists
from appointments.models import Services, Appointments

# Create your models here.
class Orders(models.Model):
    ORDER_STATUS_CHOICES = [
        ('pending', 'В ожидании'),
        ('processing', 'В обработке'),
        ('completed', 'Завершён'),
        ('cancelled', 'Отменён'),
    ]
    client = models.ForeignKey(Clients, on_delete=models.CASCADE, db_column='id_client')
    pharmacist = models.ForeignKey(Pharmacists, on_delete=models.SET_NULL, null=True, blank=True, db_column='id_pharmacist')
    order_date = models.DateTimeField(default=timezone.now)
    total_amount = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)
    order_status = models.CharField(max_length=20, choices=ORDER_STATUS_CHOICES)

    class Meta:
        db_table = 'Orders'
        ordering = ['-order_date']

    def __str__(self):
        return f'Заказ #{self.id} от {self.client}'

class OrderDrugs(models.Model):
    order = models.ForeignKey(Orders, on_delete=models.CASCADE, db_column='id_order', related_name='items')
    drug = models.ForeignKey(Drugs, on_delete=models.CASCADE, db_column='id_drug')
    quantity = models.IntegerField()
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    subtotal = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        db_table = 'Order_Drugs'
        unique_together = (('order', 'drug'),)  # составной первичный ключ

    def __str__(self):
        return f'{self.drug} x{self.quantity} в заказе {self.order.id}'

class OrderServices(models.Model):
    order = models.ForeignKey(Orders, on_delete=models.CASCADE, db_column='id_order')
    service = models.ForeignKey(Services, on_delete=models.SET_NULL, null=True, blank=True, db_column='id_services')
    quantity = models.IntegerField(default=1)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    service_name = models.CharField(max_length=100)
    subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    appointment = models.ForeignKey(Appointments, on_delete=models.SET_NULL, null=True, blank=True, db_column='id_appointment')

    class Meta:
        db_table = 'Order_Services'
        unique_together = (('order', 'service'),)

    def __str__(self):
        return f'{self.service_name} в заказе {self.order.id}'

class Cart(models.Model):
    client = models.OneToOneField(Clients, on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Корзина клиента {self.client.profile}"

class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    drug = models.ForeignKey(Drugs, on_delete=models.CASCADE)
    quantity = models.IntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.drug.name} x{self.quantity}"
