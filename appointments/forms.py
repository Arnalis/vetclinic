from django import forms
from clients.models import Clients, Patients
from .models import MedicalRecords, Appointments

class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointments
        fields = ['patient', 'appointment_date', 'appointment_time', 'reason']
        
        # РУССКИЕ НАЗВАНИЯ ПОЛЕЙ
        labels = {
            'patient': 'Питомец',
            'appointment_date': 'Дата приёма',
            'appointment_time': 'Время приёма',
            'reason': 'Причина обращения',
        }
        
        widgets = {
            'appointment_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'appointment_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Опишите причину обращения'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            client = Clients.objects.get(profile__users_data=user)
            self.fields['patient'].queryset = Patients.objects.filter(client=client)
            self.fields['patient'].widget.attrs.update({'class': 'form-control'})
            self.fields['patient'].empty_label = "Выберите питомца"


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patients
        fields = ['name', 'species', 'breed', 'birth_date', 'weight', 'color', 'sex', 'photo']
        
        # РУССКИЕ НАЗВАНИЯ ПОЛЕЙ
        labels = {
            'name': 'Кличка',
            'species': 'Вид животного',
            'breed': 'Порода',
            'birth_date': 'Дата рождения',
            'weight': 'Вес (кг)',
            'color': 'Окрас',
            'sex': 'Пол',
            'photo': 'Фото питомца',
        }

        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Кличка'}),
            'species': forms.Select(attrs={'class': 'form-control'}),
            'breed': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Порода'}),
            'birth_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'weight': forms.NumberInput(attrs={'step': '0.001', 'class': 'form-control', 'placeholder': 'Вес (кг)'}),
            'color': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Окрас'}),
            'sex': forms.Select(attrs={'class': 'form-control'}),
            'photo': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }

class MedicalRecordForm(forms.ModelForm):
    class Meta:
        model = MedicalRecords
        fields = ['symptoms', 'diagnosis', 'treatment', 'recommendations']
        labels = {
            'symptoms': 'Симптомы',
            'diagnosis': 'Диагноз',
            'treatment': 'Назначенное лечение',
            'recommendations': 'Рекомендации',
        }
        widgets = {
            'symptoms': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Что беспокоит?'}),
            'diagnosis': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Поставленный диагноз'}),
            'treatment': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Назначенные препараты и процедуры'}),
            'recommendations': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Советы владельцу'}),
        }