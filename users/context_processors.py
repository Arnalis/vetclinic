from .models import Notifications


def unread_notifications(request):
    """Счётчик непрочитанных уведомлений для колокольчика в шапке."""
    if request.user.is_authenticated:
        return {'unread_count': Notifications.objects.filter(
            users_data=request.user, is_read=False).count()}
    return {'unread_count': 0}
