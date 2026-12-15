"""매월/매년 항목의 결제일이 지나면 결제를 기록하고 다음 결제일로 넘긴다.

넘기지 않으면 매달 결제하는 구독도 결제일 다음 날부터 "만료됨"이 되고 다음 결제 알림이
생기지 않는다. 결제일 당일까지는 그대로 두고 다음 날 넘기며, 해지한 항목과 1회성 항목은
넘기지 않는다. 스케줄러가 멈췄다 돌아와도 한 번에 따라잡고, 같은 날 다시 돌려도 결과가
같다. 지나간 결제일은 BillingPayment로 남아 통계·달력이 지난 결제를 보여 준다.
"""

from datetime import date

from django.utils import timezone

from apps.items.models import BillingPayment, ExpiryItem
from apps.items.services.occurrences import CYCLE_MONTHS, scheduled_on
from apps.items.services.stats import invalidate_item_stats_cache


def passed_billing_dates(item: ExpiryItem, *, today: date) -> tuple[list[date], date]:
    """다음 결제일부터 오늘 전까지 지나간 결제일들과 그 뒤 첫 결제일.

    매번 원래 날짜에서 계산해서 말일 당김이 쌓이지 않게 한다.

    Args:
        item: 매월/매년 항목.
        today: 기준일.

    Returns:
        (지나간 결제일 목록, 오늘 이후(오늘 포함)의 첫 결제일).
    """
    passed = []
    periods = 0
    while (on := scheduled_on(item, periods)) < today:
        passed.append(on)
        periods += 1
    return passed, on


def next_billing_date(item: ExpiryItem, *, today: date) -> date:
    """오늘 이후(오늘 포함)의 첫 결제일.

    Args:
        item: 매월/매년 항목.
        today: 기준일.

    Returns:
        첫 결제일.
    """
    return passed_billing_dates(item, today=today)[1]


def record_payments(item: ExpiryItem, dates) -> None:
    """지나간 결제를 지금 금액으로 기록한다. 이미 결제가 기록된 달은 건너뛴다.

    Args:
        item: 항목.
        dates: 기록할 결제일들.
    """
    dates = sorted(dates)
    if not dates:
        return
    paid_months = {
        (paid_on.year, paid_on.month)
        for paid_on in item.payments.filter(paid_on__gte=dates[0].replace(day=1)).values_list(
            "paid_on", flat=True
        )
    }
    BillingPayment.objects.bulk_create(
        [
            BillingPayment(item=item, paid_on=on, amount=item.amount)
            for on in _unpaid_slots(dates, paid_months)
        ],
        ignore_conflicts=True,
    )


def _paid_in_same_slot(item: ExpiryItem, on: date) -> bool:
    """그 달에 이미 결제 기록이 있는지(services/occurrences.py의 `same_slot`)."""
    return item.payments.filter(paid_on__year=on.year, paid_on__month=on.month).exists()


def _unpaid_slots(dates, paid_months: set[tuple[int, int]]) -> list[date]:
    """이미 결제가 기록된 달을 빼고 한 달에 하나씩만 남긴다.

    Args:
        dates: 결제일들(오름차순).
        paid_months: 결제가 있는 (연, 월). 남긴 달이 추가된다.

    Returns:
        기록할 결제일들.
    """
    kept = []
    for on in dates:
        if (on.year, on.month) in paid_months:
            continue
        paid_months.add((on.year, on.month))
        kept.append(on)
    return kept


def settle_past_due(item: ExpiryItem, *, record_entered: bool, today: date | None = None) -> None:
    """저장한 매월/매년 항목의 결제일이 이미 지났으면 바로 다음 결제일로 넘긴다.

    넘김 작업이 이런 항목의 지난 주기를 모두 결제로 기록하지 않게 저장하는 자리에서 넘긴다.

    Args:
        item: 저장한 항목.
        record_entered: 사용자가 지난 날짜를 결제일로 입력했는지. 그러면 그 결제 하나만
            기록한다(그 뒤 주기는 추측). 그 달에 이미 결제가 있으면 기록하지 않는다.
            1회성 → 매월 변경이나 해지 후 재개면 False(지난 날짜는 결제가 아니었다).
        today: 기준일. 비우면 오늘.
    """
    today = today or timezone.localdate()
    if item.billing_cycle not in CYCLE_MONTHS or item.is_cancelled or item.expiry_date >= today:
        return
    passed, next_date = passed_billing_dates(item, today=today)
    if record_entered and not _paid_in_same_slot(item, passed[0]):
        record_payments(item, passed[:1])
    item.expiry_date = next_date
    ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=next_date)


def advance_recurring_items(*, today: date | None = None) -> int:
    """결제일이 지난 매월/매년 항목의 결제를 기록하고 다음 결제일로 넘긴다.

    Args:
        today: 기준일. 비우면 오늘.

    Returns:
        넘긴 항목 수.
    """
    today = today or timezone.localdate()
    due = ExpiryItem.objects.filter(
        billing_cycle__in=CYCLE_MONTHS.keys(),
        is_cancelled=False,
        expiry_date__lt=today,
    )

    due = list(due)
    # 예정 금액(같은 달 결제가 있으면 숨김)과 지나간 뒤의 기록이 같도록 그 달은 건너뛴다.
    paid_months: dict[int, set[tuple[int, int]]] = {}
    oldest = min((item.expiry_date for item in due), default=today)
    for item_id, paid_on in BillingPayment.objects.filter(
        item__in=due, paid_on__gte=oldest.replace(day=1)
    ).values_list("item_id", "paid_on"):
        paid_months.setdefault(item_id, set()).add((paid_on.year, paid_on.month))

    advanced = []
    payments = []
    for item in due:
        passed, item.expiry_date = passed_billing_dates(item, today=today)
        passed = _unpaid_slots(passed, paid_months.setdefault(item.id, set()))
        payments += [BillingPayment(item=item, paid_on=on, amount=item.amount) for on in passed]
        advanced.append(item)

    BillingPayment.objects.bulk_create(payments, ignore_conflicts=True, batch_size=500)
    # bulk_update는 updated_at(사용자가 고친 시각)을 건드리지 않는다.
    ExpiryItem.objects.bulk_update(advanced, ["expiry_date"], batch_size=500)
    for user_id in {item.user_id for item in advanced}:
        invalidate_item_stats_cache(user_id, today=today)
    return len(advanced)
