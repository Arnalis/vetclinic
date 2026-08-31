from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import UsersData, Profiles, Notifications

@admin.register(UsersData)
class UsersDataAdmin(UserAdmin):
    list_display = ('email', 'role', 'is_active', 'is_staff', 'created_at')
    list_filter = ('role', 'is_active', 'is_staff')
    search_fields = ('email',)
    ordering = ('email',)
    
    # Поля, которые можно видеть, но нельзя редактировать
    readonly_fields = ('created_at',)  # <-- ДОБАВЛЯЕМ СЮДА created_at

    # Поля, отображаемые при редактировании (УБИРАЕМ created_at из fieldsets)
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Permissions', {'fields': ('role', 'is_active', 'is_staff', 'groups', 'user_permissions')}),
        # ('Important dates', {'fields': ('created_at',)}),  <-- УДАЛИТЕ ЭТУ СТРОКУ
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'role', 'password1', 'password2', 'is_active', 'is_staff'),
        }),
    )

admin.site.register(Profiles)
admin.site.register(Notifications)