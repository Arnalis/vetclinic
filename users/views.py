from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from .forms import UserRegisterForm
from .models import Notifications

def register(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            form.save() # Создаст пользователя в таблице Users_Data
            messages.success(request, 'Аккаунт успешно создан! Теперь вы можете войти.')
            return redirect('login')
    else:
        form = UserRegisterForm()
    return render(request, 'registration/register.html', {'form': form})


# ===== Уведомления =====

@login_required
def notifications_list(request):
    items = Notifications.objects.filter(users_data=request.user).order_by('-created_at')[:50]
    return render(request, 'account/notifications.html', {'items': items})


@login_required
@require_POST
def notifications_read_all(request):
    Notifications.objects.filter(users_data=request.user, is_read=False).update(is_read=True)
    return redirect('notifications')
