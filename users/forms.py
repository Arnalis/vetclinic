import time

from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.core import signing
from allauth.account.forms import LoginForm, SignupForm
from captcha.fields import CaptchaField

from .models import UsersData, Profiles

# --- Настройки антибот-проверок формы регистрации ---
FORM_MIN_SECONDS = 3            # быстрее человек форму не заполнит
FORM_MAX_SECONDS = 2 * 60 * 60  # старше 2 часов форма считается устаревшей
TIMESTAMP_SALT = 'signup-form-timestamp'


def captcha_audio_enabled():
    """Озвучка капчи работает, только если в settings задан путь к flite."""
    return bool(getattr(settings, 'CAPTCHA_FLITE_PATH', None))


class UserRegisterForm(UserCreationForm):
    email = forms.EmailField(label='Email', widget=forms.EmailInput(attrs={'class': 'form-control'}))
    password1 = forms.CharField(label='Пароль', widget=forms.PasswordInput(attrs={'class': 'form-control'}))
    password2 = forms.CharField(label='Подтверждение пароля', widget=forms.PasswordInput(attrs={'class': 'form-control'}))

    captcha = CaptchaField()

    class Meta:
        model = UsersData
        fields = ['email', 'password1', 'password2']


# ЕДИНЫЙ КЛАСС CustomSignupForm (без дублей)
class CustomSignupForm(SignupForm):
    phone = forms.CharField(
        max_length=20, label='Телефон', required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+7 (900) 000-00-00'}),
    )

    # Капча-картинка (генерируется на нашем сервере, внешние сервисы не нужны)
    captcha = CaptchaField(
        label='Проверка',
        error_messages={'invalid': 'Неверный код с картинки. Попробуйте ещё раз.'},
    )

    # Honeypot: поле скрыто от человека, бот его обычно заполняет
    website = forms.CharField(
        required=False, label='Сайт',
        widget=forms.TextInput(attrs={'tabindex': '-1', 'autocomplete': 'off'}),
    )

    # Подписанная метка времени показа формы
    form_ts = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Применяем Bootstrap классы ко всем полям
        self.fields['email'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Введите ваш email'})
        self.fields['password1'].widget.attrs.update({'class': 'form-control pe-5', 'placeholder': 'Введите пароль'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control pe-5', 'placeholder': 'Повторите пароль'})
        self.fields['captcha'].widget.attrs.update({
            'class': 'form-control mt-2',
            'placeholder': 'Введите символы с картинки',
            'autocomplete': 'off',
        })
        self.audio_enabled = captcha_audio_enabled()
        # При первом показе формы ставим метку времени
        if not self.is_bound:
            self.fields['form_ts'].initial = signing.dumps(time.time(), salt=TIMESTAMP_SALT)

    def clean(self):
        cleaned = super().clean()

        # 1. Honeypot: человек это поле не видит
        if cleaned.get('website'):
            raise forms.ValidationError('Не удалось отправить форму. Попробуйте ещё раз.')

        # 2. Проверка времени заполнения
        try:
            shown_at = signing.loads(
                cleaned.get('form_ts', ''), salt=TIMESTAMP_SALT, max_age=FORM_MAX_SECONDS
            )
        except signing.BadSignature:
            raise forms.ValidationError('Форма устарела. Обновите страницу и повторите попытку.')

        if time.time() - shown_at < FORM_MIN_SECONDS:
            raise forms.ValidationError('Форма отправлена слишком быстро. Подождите пару секунд.')

        return cleaned

    def save(self, request):
        user = super().save(request)
        # Сохраняем телефон в профиль
        profile, created = Profiles.objects.get_or_create(users_data=user)
        profile.phone = self.cleaned_data['phone']
        profile.save()
        return user


# Форма входа с капчей (подключается через ACCOUNT_FORMS['login'])
class CustomLoginForm(LoginForm):
    captcha = CaptchaField(
        label='Проверка',
        error_messages={'invalid': 'Неверный код с картинки. Попробуйте ещё раз.'},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.audio_enabled = captcha_audio_enabled()
        self.fields['captcha'].widget.attrs.update({
            'class': 'form-control mt-2',
            'placeholder': 'Введите символы с картинки',
            'autocomplete': 'off',
        })
