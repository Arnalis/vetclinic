"""Автоматическая смена статусов приёма по времени (диаграмма состояний)."""
from datetime import datetime, timedelta

from django.utils import timezone

from .models import Appointments, MedicalRecords

NO_SHOW_AFTER_MINUTES = 30


def update_statuses():
    """
    scheduled   --(время приёма наступило)-->            in_progress
    scheduled / in_progress --(прошло 30 мин и врач
        так и не открыл медицинскую карту)-->            no_show   («клиент не пришёл»)

    Если врач открыл карту приёма (создана запись MedicalRecords), считаем, что клиент пришёл,
    и приём остаётся «Идёт приём» до сохранения карты врачом.
    """
    now = timezone.now()
    today = timezone.localdate()
    qs = Appointments.objects.filter(
        status__in=['scheduled', 'in_progress'],
        appointment_date__lte=today,
        appointment_time__isnull=False,
    )
    opened = set(MedicalRecords.objects.filter(appointment__in=qs).values_list('appointment_id', flat=True))

    for apt in qs:
        start = timezone.make_aware(datetime.combine(apt.appointment_date, apt.appointment_time))
        grace = max(apt.duration or 30, NO_SHOW_AFTER_MINUTES)
        end = start + timedelta(minutes=grace)

        if now > end and apt.id not in opened:
            apt.status = 'no_show'
            apt.save(update_fields=['status'])
        elif now >= start and apt.status == 'scheduled':
            apt.status = 'in_progress'
            apt.save(update_fields=['status'])
