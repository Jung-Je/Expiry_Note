from django.core.management.base import BaseCommand

from apps.billing.services import renew_due_subscriptions


class Command(BaseCommand):
    """오늘이 결제일인 유료 구독을 갱신 청구하고, 기간이 끝난 구독은 무료로 되돌린다.

    스케줄러(runscheduler)가 하루 한 번 실행한다.
    """

    help = "Charge paid subscriptions due for renewal today and downgrade expired cancellations."

    def handle(self, *args, **options):
        renewed = renew_due_subscriptions()
        self.stdout.write(self.style.SUCCESS(f"Renewed {len(renewed)} subscription(s)."))
