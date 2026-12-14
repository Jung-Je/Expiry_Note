"""항목의 결제(만료)가 일어나는 날짜들 — 통계·달력·"이번 달" 목록이 함께 쓴다.

- 지난 결제: 결제 기록(BillingPayment)만 보여 준다. 다음 결제일에서 거꾸로 계산하지
  않으니, 결제일을 바꾸거나 미루거나 해지했다 다시 켜도 이미 낸 결제는 그대로다.
- 앞으로의 결제: 다음 결제일(`expiry_date`)에서 주기대로 펼친다. 해지한 항목은 펼치지
  않고, 다음 결제일은 서비스가 끝나는 날로 보이기만 한다(금액엔 안 들어감).

services/recurring.py(결제일 넘김·결제 기록)와 같은 주기·말일 규칙을 쓴다.
"""

import copy
from dataclasses import dataclass
from datetime import date

from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.items.models import BillingPayment, ExpiryItem
from apps.items.services.dates import add_months, shift_months_keeping_day

CYCLE_MONTHS = {
    ExpiryItem.BillingCycle.MONTHLY: 1,
    ExpiryItem.BillingCycle.YEARLY: 12,
}

# with_payments()가 기간 안의 결제 기록을 미리 붙여 두는 속성 이름.
PAYMENTS_ATTR = "payments_in_range"


@dataclass(frozen=True)
class Occurrence:
    on: date
    amount: int | None
    paid: bool  # 이미 낸 결제 — 화면에 "결제됨"
    charged: bool  # 금액 합계에 들어가는지


def billing_day_of(item: ExpiryItem) -> int:
    """몇 일에 결제하는지. 말일 당김(31일 → 2월 28일)이 쌓이지 않게 넘어간 `expiry_date`가
    아니라 사용자가 정한 결제 일을 기준으로 한다."""
    return item.billing_day or item.expiry_date.day


def scheduled_on(item: ExpiryItem, periods: int) -> date:
    """다음 결제일에서 `periods` 주기 뒤의 결제일."""
    return shift_months_keeping_day(
        item.expiry_date,
        CYCLE_MONTHS[item.billing_cycle] * periods,
        preferred_day=billing_day_of(item),
    )


def _month_index(day: date) -> int:
    return day.year * 12 + day.month - 1


def _scheduled_between(item: ExpiryItem, start: date, end: date) -> list[date]:
    """다음 결제일부터 앞으로 잡혀 있는 결제일들. 1회성·해지한 항목은 다음 결제일 하나."""
    if item.billing_cycle not in CYCLE_MONTHS or item.is_cancelled:
        return [item.expiry_date] if start <= item.expiry_date < end else []

    step = CYCLE_MONTHS[item.billing_cycle]
    # start가 있는 달 바로 앞 주기부터 — 먼 달도 한 주기씩 걷지 않고 바로 계산한다.
    periods = max(0, (_month_index(start) - _month_index(item.expiry_date)) // step - 1)
    found = []
    while (occurrence := scheduled_on(item, periods)) < end:
        if occurrence >= start:
            found.append(occurrence)
        periods += 1
    return found


# 같은 주기인지 보려면 기간 앞뒤의 결제 기록도 필요하다(가장 긴 주기 = 1년).
NEARBY_MONTHS = 12


def same_period(item: ExpiryItem, a: date, b: date) -> bool:
    """두 날짜가 한 주기 안에 드는지(같은 결제로 봐야 하는지). 1회성은 같은 날만."""
    if a == b:
        return True
    if item.billing_cycle not in CYCLE_MONTHS:
        return False
    earlier, later = sorted((a, b))
    step = CYCLE_MONTHS[item.billing_cycle]
    return shift_months_keeping_day(earlier, step, preferred_day=earlier.day) > later


def _nearby(start: date, end: date) -> tuple[date, date]:
    return add_months(start, -NEARBY_MONTHS), add_months(end, NEARBY_MONTHS)


def with_payments(queryset, start: date, end: date):
    """기간 근처의 결제 기록을 한 번에 붙여 가져온다(항목마다 쿼리하지 않게)."""
    near_start, near_end = _nearby(start, end)
    return queryset.prefetch_related(
        Prefetch(
            "payments",
            queryset=BillingPayment.objects.filter(paid_on__gte=near_start, paid_on__lt=near_end),
            to_attr=PAYMENTS_ATTR,
        )
    )


def occurring_between(start: date, end: date) -> Q:
    """그 기간에 결제가 있을 수 있는 항목 — 이걸로 좁힌 뒤 `occurrences`로 정확히 본다."""
    return (
        Q(expiry_date__gte=start, expiry_date__lt=end)
        | Q(billing_cycle__in=CYCLE_MONTHS.keys(), is_cancelled=False, expiry_date__lt=end)
        | Q(payments__paid_on__gte=start, payments__paid_on__lt=end)
    )


def _nearby_payments(item: ExpiryItem, start: date, end: date) -> list[BillingPayment]:
    prefetched = getattr(item, PAYMENTS_ATTR, None)
    if prefetched is None:
        near_start, near_end = _nearby(start, end)
        prefetched = item.payments.filter(paid_on__gte=near_start, paid_on__lt=near_end)
    return list(prefetched)


def occurrences(item: ExpiryItem, start: date, end: date) -> list[Occurrence]:
    """`start` 이상 `end` 미만에 이 항목의 결제(만료)가 일어나는 날짜들, 날짜순."""
    nearby = _nearby_payments(item, start, end)
    found = {
        payment.paid_on: Occurrence(payment.paid_on, payment.amount, paid=True, charged=True)
        for payment in nearby
        if start <= payment.paid_on < end
    }

    recurring = item.billing_cycle in CYCLE_MONTHS
    today = timezone.localdate()
    for on in _scheduled_between(item, start, end):
        # 이미 낸 결제와 같은 주기면 그 결제다 — 결제일을 같은 달 안에서 옮겨도(3일에 내고
        # 다음 결제를 20일로) 한 달에 두 번 잡히지 않게.
        if any(same_period(item, payment.paid_on, on) for payment in nearby):
            continue
        found[on] = Occurrence(
            on,
            item.amount,
            # 다음 결제일로 넘기기 전(자정~00:05)의 지난 결제일
            paid=recurring and not item.is_cancelled and on < today,
            # 해지한 구독의 다음 결제일은 일어나지 않는 결제
            charged=not (recurring and item.is_cancelled),
        )
    return [found[on] for on in sorted(found)]


def occurrences_between(item: ExpiryItem, start: date, end: date) -> list[date]:
    return [occurrence.on for occurrence in occurrences(item, start, end)]


def shown_on(item: ExpiryItem, occurrence: Occurrence) -> ExpiryItem:
    """`occurrence` 날짜의 결제로 보이는 저장하지 않는 사본 — 화면이 날짜 칸·D-day·
    상태를 그 결제일 기준으로 계산하게 하려는 것이다. 상세로 들어가면 실제 다음
    결제일이 보인다."""
    shown = copy.copy(item)
    shown.expiry_date = occurrence.on
    shown.shown_paid = occurrence.paid
    # 지난 결제는 그때 금액, 일어나지 않는 결제(해지한 구독의 끝나는 날)는 금액 없음 —
    # 목록의 금액 합계가 통계(대시보드 카드)와 같게.
    shown.amount = occurrence.amount if occurrence.charged else None
    return shown


def place_in_month(items, month_start: date, month_end: date) -> list[ExpiryItem]:
    """각 항목을 그 달의 결제일로 보이게 펼쳐 날짜순으로 돌려준다(그 달에 결제가 없으면 빠짐)."""
    entries = [
        shown_on(item, occurrence)
        for item in items
        for occurrence in occurrences(item, month_start, month_end)
    ]
    entries.sort(key=lambda entry: (entry.expiry_date, entry.id))
    return entries
