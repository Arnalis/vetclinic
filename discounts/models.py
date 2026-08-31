from django.db import models

# Create your models here.
class DiscountRules(models.Model):
    RULE_TYPE_CHOICES = [
        ('birthday', 'День рождения'),
        ('loyalty', 'Лояльность'),
        ('seasonal', 'Сезонная'),
        ('bulk', 'Объёмная'),
        ('promo', 'Промокод'),
    ]
    DISCOUNT_TYPE_CHOICES = [
        ('percentage', 'Процент'),
        ('fixed', 'Фиксированная'),
    ]
    rule_name = models.CharField(max_length=100)
    rule_type = models.CharField(max_length=30, choices=RULE_TYPE_CHOICES)
    min_order_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    min_visit_count = models.IntegerField(default=0)
    required_level = models.CharField(max_length=30, default='regular')
    discount_type = models.CharField(max_length=20, choices=DISCOUNT_TYPE_CHOICES)
    discount_value = models.DecimalField(max_digits=8, decimal_places=2)
    priority = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'Discount_Rules'

    def __str__(self):
        return self.rule_name

class PromoCodes(models.Model):
    code = models.CharField(max_length=50, unique=True)
    rule = models.ForeignKey(DiscountRules, on_delete=models.CASCADE, db_column='id_rule')
    usage_limit = models.IntegerField(null=True, blank=True)
    used_count = models.IntegerField(default=0)
    per_user_limit = models.IntegerField(default=1)
    is_active = models.BooleanField(default=True)
    expiry_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'Promo_Codes'

    def __str__(self):
        return self.code