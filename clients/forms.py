from django import forms
from users.models import Profiles
from PIL import Image
from io import BytesIO
from django.core.files.base import ContentFile

class ClientProfileForm(forms.ModelForm):
    class Meta:
        model = Profiles
        fields = ['first_name', 'second_name', 'middle_name', 'birth_date', 'avatar', 'phone']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Имя'}),
            'second_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Фамилия'}),
            'middle_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Отчество'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+7 (900) 000-00-00'}),
        }

    def save(self, commit=True):
        instance = super().save(commit=False)
        avatar = self.cleaned_data.get('avatar')

        if avatar:
            # Открываем изображение
            img = Image.open(avatar)

            # Если картинка с прозрачностью (PNG), конвертируем в RGB
            if img.mode in ('RGBA', 'LA', 'P'):
                img = img.convert('RGB')

            # Вычисляем центр для квадратной обрезки
            width, height = img.size
            min_side = min(width, height)
            left = (width - min_side) / 2
            top = (height - min_side) / 2
            right = (width + min_side) / 2
            bottom = (height + min_side) / 2

            # Обрезаем по центру
            img = img.crop((left, top, right, bottom))

            # Уменьшаем до 400x400 (идеально для круга)
            img = img.resize((400, 400), Image.LANCZOS)

            # Сохраняем в буфер
            buffer = BytesIO()
            img.save(buffer, format='JPEG', quality=90)
            
            # Генерируем новое имя файла
            filename = f"avatar_{instance.id or 'new'}.jpg"
            instance.avatar.save(filename, ContentFile(buffer.getvalue()), save=False)

        if commit:
            instance.save()
        return instance
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Полностью скрываем блок "Currently: ... Clear" у аватара
        self.fields['avatar'].widget.attrs['style'] = 'display:none;'