from django.core.management.base import BaseCommand

from pharmacy.services import refresh_inventory_status, notify_expiring_batches


class Command(BaseCommand):
    help = 'Обновляет статусы партий и создаёт оповещения о сроках годности (запуск по расписанию).'

    def handle(self, *args, **options):
        refresh_inventory_status()
        created = notify_expiring_batches()
        self.stdout.write(self.style.SUCCESS(f'Готово. Создано уведомлений: {created}'))
