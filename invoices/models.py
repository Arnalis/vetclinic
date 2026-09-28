from django.db import models
from orders.models import Orders
from clients.models import Clients

# Create your models here.
class Invoices(models.Model):
    STATUS_CHOICES = [
        ('draft', 'Черновик'),
        ('issued', 'Выставлен'),
        ('paid', 'Оплачен'),
    ]
    # Счёт может быть привязан ЛИБО к заказу (аптека), ЛИБО к приёму (клиника)
    order = models.ForeignKey(
        Orders, on_delete=models.CASCADE,
        db_column='id_order', null=True, blank=True
    )
    appointment = models.ForeignKey(
        'appointments.Appointments', on_delete=models.CASCADE,
        null=True, blank=True, db_column='id_appointment',
        related_name='invoices', verbose_name='Приём'
    )
    discount_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    final_amount = models.DecimalField(max_digits=8, decimal_places=2)
    issue_date = models.DateField()
    paid_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    payment_method = models.CharField(max_length=30)

    class Meta:
        db_table = 'Invoices'
    
    def __str__(self):
        if self.order_id:
            return f'Счёт #{self.id} к заказу {self.order.id}'
        elif self.appointment_id:
            return f'Счёт #{self.id} к приёму {self.appointment.id}'
        return f'Счёт #{self.id}'

class AppliedDiscounts(models.Model):
    invoice = models.ForeignKey(Invoices, on_delete=models.CASCADE, db_column='id_invoice')
    rule = models.ForeignKey('discounts.DiscountRules', on_delete=models.SET_NULL, null=True, blank=True, db_column='id_rule')
    promo = models.ForeignKey('discounts.PromoCodes', on_delete=models.SET_NULL, null=True, blank=True, db_column='id_promo')
    discount_type = models.CharField(max_length=50)  # например, 'birthday', 'loyalty'
    description = models.TextField(blank=True, null=True)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=8, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'Applied_Discounts'

class LoyaltyTransactions(models.Model):
    TRANSACTION_CHOICES = [
        ('accrual', 'Начисление'),
        ('spent', 'Списание'),
        ('adjustment', 'Корректировка'),
    ]
    client = models.ForeignKey(Clients, on_delete=models.CASCADE, db_column='id_client')
    invoice = models.ForeignKey(Invoices, on_delete=models.SET_NULL, null=True, blank=True, db_column='id_invoice')
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_CHOICES)
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'Loyalty_Transactions'