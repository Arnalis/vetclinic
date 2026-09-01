from django import forms
from allauth.account.forms import SignupForm
from .models import UsersData, Profiles
from django.contrib.auth.forms import UserCreationForm  # <-- Добавлено
from captcha.fields import CaptchaField     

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
    phone = forms.CharField(max_length=20, label='Телефон', required=True, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+7 (900) 000-00-00'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Применяем Bootstrap классы ко всем полям
        self.fields['email'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Введите ваш email'})
        self.fields['password1'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Введите пароль'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control', 'placeholder': 'Повторите пароль'})

    def save(self, request):
        user = super().save(request)
        # Сохраняем телефон в профиль
        profile, created = Profiles.objects.get_or_create(users_data=user)
        profile.phone = self.cleaned_data['phone']
        profile.save()
        return user