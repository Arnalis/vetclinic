from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone
from django.core.exceptions import ValidationError
from datetime import datetime, timedelta
from datetime import date as dt_date
from datetime import time as dt_time
from clients.models import Clients, Patients
from .models import MedicalRecords, Appointments, Prescriptions

#Оценки
from .models import Reviews
class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointments
        fields = ['patient', 'doctor', 'appointment_date', 'appointment_time', 'reason']
        labels = {
            'patient': 'Питомец',
            'appointment_date': 'Дата приёма',
            'appointment_time': 'Время приёма',
            'reason': 'Причина обращения',
        }
        widgets = {
            'appointment_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Опишите причину обращения'}),
            'doctor': forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        doctor = kwargs.pop('doctor', None)
        date = kwargs.pop('date', None)
        super().__init__(*args, **kwargs)

        # Начальное значение даты
        if date:
            if isinstance(date, str):
                try:
                    date = datetime.strptime(date, '%Y-%m-%d').date()
                except (ValueError, TypeError):
                    date = None
            if date:
                self.fields['appointment_date'].initial = date

        if user:
            client = Clients.objects.get(profile__users_data=user)
            self.fields['patient'].queryset = Patients.objects.filter(client=client)
            self.fields['patient'].widget.attrs.update({'class': 'form-control'})
            self.fields['patient'].empty_label = "Выберите питомца"

        self.fields['appointment_time'] = forms.ChoiceField(
            choices=self.get_available_slots(doctor, date),
            widget=forms.Select(attrs={'class': 'form-control'})
        )

    def get_available_slots(self, doctor, date):
        if not doctor or not date:
            return [('', 'Сначала выберите дату')]

        if isinstance(date, str):
            try:
                date = datetime.strptime(date, '%Y-%m-%d').date()
            except (ValueError, TypeError):
                return [('', 'Некорректная дата')]

        # Проверка диапазона дат
        today = timezone.localdate()
        max_date = today + timedelta(days=60)
        if date < today:
            return [('', 'Нельзя выбрать прошедшую дату')]
        if date > max_date:
            return [('', 'Можно записаться максимум на 2 месяца вперед')]

        start_work = datetime.combine(date, dt_time(8, 0))
        end_work = datetime.combine(date, dt_time(20, 0))

        slot_duration = timedelta(minutes=30)
        buffer = timedelta(minutes=15)
        total_slot = slot_duration + buffer

        busy_appointments = Appointments.objects.filter(
            doctor=doctor,
            appointment_date=date,
            status__in=['scheduled', 'in_progress']
        )
        busy_times = [apt.appointment_time for apt in busy_appointments]

        # на сегодня нельзя выбрать время, которое уже наступило
        now_time = timezone.localtime().time() if date == today else None

        available_slots = []
        current = start_work
        while current + slot_duration <= end_work:
            slot_time = current.time()
            if now_time is not None and slot_time <= now_time:
                current += total_slot
                continue
            if slot_time not in busy_times:
                available_slots.append(
                    (slot_time.strftime('%H:%M'), slot_time.strftime('%H:%M'))
                )
            current += total_slot

        if not available_slots:
            return [('', 'На эту дату нет свободного времени')]

        return available_slots

    def clean(self):
        cleaned_data = super().clean()
        doctor = cleaned_data.get('doctor')
        date = cleaned_data.get('appointment_date')
        time_str = cleaned_data.get('appointment_time')

        if date:
            today = timezone.localdate()
            max_date = today + timedelta(days=60)
            if date < today:
                self.add_error('appointment_date', 'Нельзя записаться на прошедшую дату.')
            if date > max_date:
                self.add_error('appointment_date', 'Вы можете записаться максимум на 2 месяца вперед.')

        if date and time_str and date == timezone.localdate():
            if datetime.strptime(time_str, '%H:%M').time() <= timezone.localtime().time():
                raise ValidationError('Нельзя записаться на время, которое уже прошло.')

        if doctor and date and time_str:
            time_obj = datetime.strptime(time_str, '%H:%M').time()
            buffer = timedelta(minutes=15)
            duration = timedelta(minutes=30)
            start_dt = datetime.combine(date, time_obj)
            end_dt = start_dt + duration
            busy_start = start_dt - buffer
            busy_end = end_dt + buffer

            overlapping = Appointments.objects.filter(
                doctor=doctor,
                appointment_date=date,
                status__in=['scheduled', 'in_progress']
            ).exclude(pk=self.instance.pk if self.instance else None)

            for apt in overlapping:
                apt_start = datetime.combine(apt.appointment_date, apt.appointment_time)
                apt_end = apt_start + timedelta(minutes=apt.duration)
                if busy_start < apt_end + buffer and busy_end > apt_start - buffer:
                    raise ValidationError('Это время уже занято. Пожалуйста, выберите другой слот.')

        return cleaned_data


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patients
        fields = ['name', 'species', 'breed', 'birth_date', 'weight', 'color', 'sex', 'photo']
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

class ReviewForm(forms.ModelForm):
    RATING_CHOICES = [(i, str(i)) for i in range(5, 0, -1)]  # порядок 5,4,3,2,1

    rating = forms.ChoiceField(
        choices=RATING_CHOICES,
        widget=forms.RadioSelect(attrs={'class': 'rating-radio'}),
        label='Ваша оценка'
    )

    class Meta:
        model = Reviews
        fields = ['rating', 'comment']
        widgets = {
            'comment': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Расскажите о вашем опыте (необязательно)'
            }),
        }
        labels = {'comment': 'Комментарий'}


class PrescriptionForm(forms.ModelForm):
    """Рецепт на рецептурный препарат (выписывается врачом при заполнении карты)."""
    class Meta:
        model = Prescriptions
        fields = ['drug', 'dosage', 'frequency', 'duration', 'instructions']
        labels = {
            'drug': 'Препарат',
            'dosage': 'Дозировка',
            'frequency': 'Кратность приёма',
            'duration': 'Курс (дней)',
            'instructions': 'Указания',
        }
        widgets = {
            'drug': forms.Select(attrs={'class': 'form-control'}),
            'dosage': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '1 таблетка'}),
            'frequency': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '2 раза в день'}),
            'duration': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'instructions': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'После еды'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from pharmacy.models import Drugs
        self.fields['drug'].queryset = Drugs.objects.filter(prescription_required=True).order_by('name')
        self.fields['drug'].empty_label = 'Выберите препарат'


PrescriptionFormSet = inlineformset_factory(
    MedicalRecords, Prescriptions, form=PrescriptionForm, fk_name='record',
    extra=1, can_delete=True,
)
