from django.core.management.base import BaseCommand

from apps.notifications.services import generate_due_notifications


class Command(BaseCommand):
    """남은 날이 알림 시점(notify_days_before) 이하인 항목의 알림을 만든다.

    스케줄러가 하루 한 번 실행한다. 여러 번 실행해도 같은 항목·날짜의 알림은 하나다.
    """

    help = "Create in-app notifications for items whose notify_days_before matches today."

    def handle(self, *args, **options):
        created = generate_due_notifications()
        self.stdout.write(self.style.SUCCESS(f"Created {len(created)} notification(s)."))
