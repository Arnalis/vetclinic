from .models import AuditLog

def log_action(request, action, model_name=None, object_id=None):
    """Записывает действие пользователя в журнал"""
    AuditLog.objects.create(
        user=request.user if request.user.is_authenticated else None,
        action=action,
        model_name=model_name,
        object_id=object_id,
        ip_address=request.META.get('REMOTE_ADDR')
    )