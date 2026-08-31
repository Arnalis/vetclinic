from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from allauth.account.models import EmailAddress
from .models import UsersData, Profiles, Notifications

@admin.register(UsersData)
class UsersDataAdmin(UserAdmin):
    list_display = ('email', 'role', 'is_active', 'is_staff', 'created_at')
    list_filter = ('role', 'is_active', 'is_staff')
    search_fields = ('email',)
    ordering = ('email',)
    
    # Поля, которые можно видеть, но нельзя редактировать
    readonly_fields = ('created_at',)

    # Поля при редактировании пользователя (БЕЗ username, first_name, last_name, date_joined)
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Permissions', {'fields': ('role', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('created_at',)}),
    )

    # Поля при создании нового пользователя
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'role', 'password1', 'password2', 'is_active', 'is_staff'),
        }),
    )

    # ВАЖНО: Добавляем метод для авто-подтверждения почты сотрудников
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        
        # Если пользователь - сотрудник (врач, фармацевт, админ), автоматически подтверждаем его почту
        if obj.is_staff or obj.is_superuser:
            email, created = EmailAddress.objects.get_or_create(user=obj, email=obj.email)
            if created or not email.verified:
                email.verified = True  # Помечаем как подтвержденную
                email.primary = True   # Делаем основной
                email.save()

admin.site.register(Profiles)
admin.site.register(Notifications)