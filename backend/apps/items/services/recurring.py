"""매월/매년 결제 항목의 결제일이 지나면 다음 결제일로 넘긴다.

항목에는 날짜가 하나(`expiry_date`)뿐이라, 넘기지 않으면 매달 결제하는 구독도
결제일 다음 날부터 "만료됨"이 되고 다음 결제 알림이 생기지 않는다.

- 결제일 당일까지는 그대로 두고(D-day "오늘"), 다음 날부터 넘긴다.
- 해지 완료(`is_cancelled`)한 항목과 1회성 항목은 넘기지 않는다.
- 스케줄러가 며칠~몇 달 멈췄다 돌아와도 오늘 이후의 첫 결제일까지 한 번에 넘긴다.
- 알림은 (항목, 날짜)마다 하나라 날짜가 바뀌면 다음 결제의 알림이 새로 생긴다.

하루 한 번 실행을 전제로 한다(`advance_billing_dates` 관리 명령어). 같은 날 다시
돌려도 이미 넘긴 항목은 조건에 걸리지 않아 결과가 같다.

넘기면서 지나간 결제일은 결제 기록(BillingPayment)으로 남긴다 — 통계·달력·"이번 달"
목록은 지난 결제를 이 기록으로 보여 준다(services/occurrences.py). 그래서 넘긴 뒤에도
이번 달에 이미 낸 결제가 남고, 나중에 결제일·금액을 바꿔도 지난 결제는 그대로다.
"""

from datetime import date

from django.utils import timezone

from apps.items.models import BillingPayment, ExpiryItem
from apps.items.services.dates import add_months
from apps.items.services.occurrences import CYCLE_MONTHS, same_period, scheduled_on
from apps.items.services.stats import invalidate_item_stats_cache


def passed_billing_dates(item: ExpiryItem, *, today: date) -> tuple[list[date], date]:
    """다음 결제일부터 오늘 전까지 지나간 결제일들과, 오늘 이후(오늘 포함)의 첫 결제일.

    매번 원래 날짜에서 계산해서 말일 당김이 쌓이지 않게 한다.
    """
    passed = []
    periods = 0
    while (on := scheduled_on(item, periods)) < today:
        passed.append(on)
        periods += 1
    return passed, on


def next_billing_date(item: ExpiryItem, *, today: date) -> date:
    """오늘 이후(오늘 포함)의 첫 결제일."""
    return passed_billing_dates(item, today=today)[1]


def record_payments(item: ExpiryItem, dates) -> None:
    """지나간 결제를 기록한다(같은 날짜는 한 번만)."""
    BillingPayment.objects.bulk_create(
        [BillingPayment(item=item, paid_on=on, amount=item.amount) for on in dates],
        ignore_conflicts=True,
    )


def _paid_in_same_period(item: ExpiryItem, on: date) -> bool:
    """앞뒤 한 주기 안에 이미 결제 기록이 있는지 — 결제일을 같은 주기의 다른 날로 고쳤을 때
    한 주기에 두 번 결제한 것처럼 되지 않게."""
    near = item.payments.filter(
        paid_on__gt=add_months(on, -CYCLE_MONTHS[item.billing_cycle]),
        paid_on__lt=add_months(on, CYCLE_MONTHS[item.billing_cycle]),
    ).values_list("paid_on", flat=True)
    return any(same_period(item, paid_on, on) for paid_on in near)


def settle_past_due(item: ExpiryItem, *, record_entered: bool, today: date | None = None) -> None:
    """저장한 매월/매년 항목의 결제일이 이미 지났으면 바로 다음 결제일로 넘긴다.

    - 사용자가 지난 날짜를 결제일로 입력했으면(`record_entered`) 그 결제 하나만 기록한다.
      "12/8에 냈다"는 사용자가 알려준 결제지만, 그 뒤로 지나간 주기들은 추측이라서.
      같은 주기에 이미 기록된 결제가 있으면(3일 → 2일로 고침) 새로 기록하지 않는다.
    - 1회성 항목을 매월로 바꾸거나 해지했다 다시 켠 경우엔 아무것도 기록하지 않는다
      (지난 날짜는 결제가 아니었다).
    넘김 작업(`advance_recurring_items`)이 이런 항목의 지난 주기를 모두 결제로 기록하지
    않게, 저장하는 자리에서 바로 넘긴다.
    """
    today = today or timezone.localdate()
    if item.billing_cycle not in CYCLE_MONTHS or item.is_cancelled or item.expiry_date >= today:
        return
    passed, next_date = passed_billing_dates(item, today=today)
    if record_entered and not _paid_in_same_period(item, passed[0]):
        record_payments(item, passed[:1])
    item.expiry_date = next_date
    ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=next_date)


def advance_recurring_items(*, today: date | None = None) -> int:
    """결제일이 지난 매월/매년 항목의 결제를 기록하고 다음 결제일로 넘긴다. 넘긴 개수를 돌려준다."""
    today = today or timezone.localdate()
    due = ExpiryItem.objects.filter(
        billing_cycle__in=CYCLE_MONTHS.keys(),
        is_cancelled=False,
        expiry_date__lt=today,
    )

    advanced = []
    payments = []
    for item in due:
        passed, item.expiry_date = passed_billing_dates(item, today=today)
        payments += [BillingPayment(item=item, paid_on=on, amount=item.amount) for on in passed]
        advanced.append(item)

    BillingPayment.objects.bulk_create(payments, ignore_conflicts=True, batch_size=500)
    # save()가 아니라 bulk_update — updated_at(사용자가 고친 시각)을 건드리지 않는다.
    ExpiryItem.objects.bulk_update(advanced, ["expiry_date"], batch_size=500)
    for user_id in {item.user_id for item in advanced}:
        invalidate_item_stats_cache(user_id, today=today)
    return len(advanced)
