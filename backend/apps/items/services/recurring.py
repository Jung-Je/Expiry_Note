"""매월/매년 결제 항목의 결제일이 지나면 다음 결제일로 넘긴다.

항목에는 날짜가 하나(`expiry_date`)뿐이라, 넘기지 않으면 매달 결제하는 구독도
결제일 다음 날부터 "만료됨"이 되고 다음 결제 알림이 생기지 않는다.

- 결제일 당일까지는 그대로 두고(D-day "오늘"), 다음 날부터 넘긴다.
- 해지 완료(`is_cancelled`)한 항목과 1회성 항목은 넘기지 않는다.
- 스케줄러가 며칠~몇 달 멈췄다 돌아와도 오늘 이후의 첫 결제일까지 한 번에 넘긴다.
- 알림은 (항목, 날짜)마다 하나라 날짜가 바뀌면 다음 결제의 알림이 새로 생긴다.

하루 한 번 실행을 전제로 한다(`advance_billing_dates` 관리 명령어). 같은 날 다시
돌려도 이미 넘긴 항목은 조건에 걸리지 않아 결과가 같다.
"""

from datetime import date

from django.utils import timezone

from apps.items.models import ExpiryItem
from apps.items.services.dates import shift_months_keeping_day
from apps.items.services.stats import invalidate_item_stats_cache

CYCLE_MONTHS = {
    ExpiryItem.BillingCycle.MONTHLY: 1,
    ExpiryItem.BillingCycle.YEARLY: 12,
}


def next_billing_date(item: ExpiryItem, *, today: date) -> date:
    """오늘 이후(오늘 포함)의 첫 결제일."""
    step = CYCLE_MONTHS[item.billing_cycle]
    preferred_day = item.billing_day or item.expiry_date.day
    next_date = item.expiry_date
    periods = 0
    while next_date < today:
        periods += 1
        # 매번 원래 날짜에서 계산해서 말일 당김이 쌓이지 않게 한다.
        next_date = shift_months_keeping_day(
            item.expiry_date, step * periods, preferred_day=preferred_day
        )
    return next_date


def advance_recurring_items(*, today: date | None = None) -> int:
    """결제일이 지난 매월/매년 항목을 다음 결제일로 넘기고, 넘긴 개수를 돌려준다."""
    today = today or timezone.localdate()
    due = ExpiryItem.objects.filter(
        billing_cycle__in=CYCLE_MONTHS.keys(),
        is_cancelled=False,
        expiry_date__lt=today,
    )

    advanced = []
    for item in due:
        item.expiry_date = next_billing_date(item, today=today)
        advanced.append(item)

    # save()가 아니라 bulk_update — updated_at(사용자가 고친 시각)을 건드리지 않는다.
    ExpiryItem.objects.bulk_update(advanced, ["expiry_date"], batch_size=500)
    for user_id in {item.user_id for item in advanced}:
        invalidate_item_stats_cache(user_id, today=today)
    return len(advanced)
