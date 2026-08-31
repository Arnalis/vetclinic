from django.contrib import admin
from .models import DiscountRules, PromoCodes

@admin.register(DiscountRules)
class DiscountRulesAdmin(admin.ModelAdmin):
    list_display = ('rule_name', 'rule_type', 'discount_value', 'is_active')

@admin.register(PromoCodes)
class PromoCodesAdmin(admin.ModelAdmin):
    list_display = ('code', 'rule', 'used_count', 'is_active')