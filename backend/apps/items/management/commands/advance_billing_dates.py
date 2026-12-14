from django.core.management.base import BaseCommand

from apps.items.services.recurring import advance_recurring_items


class Command(BaseCommand):
    """결제일이 지난 매월/매년 항목을 다음 결제일로 넘긴다.

    하루 한 번 스케줄러로 실행하는 것을 전제로 한다(runscheduler). 같은 날 여러 번
    실행해도 결과는 같다.
    """

    help = "Move monthly/yearly items whose billing date has passed to their next billing date."

    def handle(self, *args, **options):
        count = advance_recurring_items()
        self.stdout.write(self.style.SUCCESS(f"Advanced {count} item(s)."))
