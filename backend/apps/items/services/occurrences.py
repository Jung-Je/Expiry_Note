"""항목의 결제(만료)가 일어나는 날짜를 펼친다. 통계·달력·"이번 달" 목록이 함께 쓴다.

지난 결제는 결제 기록(BillingPayment)만 보여 준다. 다음 결제일에서 거꾸로 계산하지 않아서
결제일을 바꾸거나 해지했다 다시 켜도 이미 낸 결제는 그대로다. 앞으로의 결제는 다음
결제일에서 주기대로 펼치고, 해지한 항목은 다음 결제일을 끝나는 날로만 보여 준다.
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

PAYMENTS_ATTR = "payments_in_range"


@dataclass(frozen=True)
class Occurrence:
    """결제(만료)가 일어나는 날 하나.

    Attributes:
        on: 날짜.
        amount: 금액. 지난 결제는 그때 금액이다.
        paid: 이미 낸 결제인지("결제됨").
        charged: 금액 합계에 들어가는지. 해지한 구독의 끝나는 날은 False.
    """

    on: date
    amount: int | None
    paid: bool
    charged: bool


def billing_day_of(item: ExpiryItem) -> int:
    """몇 일에 결제하는지.

    넘어간 `expiry_date`가 아니라 사용자가 정한 결제 일을 써서 말일 당김(31일 → 2월 28일)이
    쌓이지 않게 한다.
    """
    return item.billing_day or item.expiry_date.day


def scheduled_on(item: ExpiryItem, periods: int) -> date:
    """다음 결제일에서 `periods` 주기 뒤의 결제일.

    Args:
        item: 매월/매년 항목.
        periods: 0이면 다음 결제일, 1이면 그 다음 주기.

    Returns:
        그 주기의 결제일.
    """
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
    # 먼 달도 한 주기씩 걷지 않게 start 바로 앞 주기부터 계산한다.
    periods = max(0, (_month_index(start) - _month_index(item.expiry_date)) // step - 1)
    found = []
    while (occurrence := scheduled_on(item, periods)) < end:
        if occurrence >= start:
            found.append(occurrence)
        periods += 1
    return found


NEARBY_MONTHS = 1


def same_slot(a: date, b: date) -> bool:
    """같은 결제 자리(같은 달)인지. 매월·매년 결제는 한 달에 한 번이다.

    "한 주기 안"처럼 기간으로 보면 결제일을 앞당기거나(11/25 → 12/5) 매월을 매년으로
    바꿀 때 다음 실제 결제까지 숨어서 달로만 본다.

    Args:
        a: 날짜.
        b: 날짜.

    Returns:
        같은 해, 같은 달이면 True.
    """
    return (a.year, a.month) == (b.year, b.month)


def _nearby(start: date, end: date) -> tuple[date, date]:
    return add_months(start, -NEARBY_MONTHS), add_months(end, NEARBY_MONTHS)


def with_payments(queryset, start: date, end: date):
    """기간 근처의 결제 기록을 한 번에 붙여 가져온다(항목마다 쿼리하지 않게).

    Args:
        queryset: 항목 쿼리셋.
        start: 기간 시작(포함).
        end: 기간 끝(제외).

    Returns:
        결제 기록을 `PAYMENTS_ATTR`에 붙이는 쿼리셋.
    """
    near_start, near_end = _nearby(start, end)
    return queryset.prefetch_related(
        Prefetch(
            "payments",
            queryset=BillingPayment.objects.filter(paid_on__gte=near_start, paid_on__lt=near_end),
            to_attr=PAYMENTS_ATTR,
        )
    )


def occurring_between(start: date, end: date) -> Q:
    """그 기간에 결제가 있을 수 있는 항목의 조건. 좁힌 뒤 `occurrences`로 정확히 본다.

    Args:
        start: 기간 시작(포함).
        end: 기간 끝(제외).

    Returns:
        항목 쿼리셋에 거는 조건.
    """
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
    """기간 안에 이 항목의 결제(만료)가 일어나는 날들.

    Args:
        item: 항목.
        start: 기간 시작(포함).
        end: 기간 끝(제외).

    Returns:
        날짜순 `Occurrence` 목록.
    """
    nearby = _nearby_payments(item, start, end)
    found = {
        payment.paid_on: Occurrence(payment.paid_on, payment.amount, paid=True, charged=True)
        for payment in nearby
        if start <= payment.paid_on < end
    }

    recurring = item.billing_cycle in CYCLE_MONTHS
    today = timezone.localdate()
    for on in _scheduled_between(item, start, end):
        # 같은 달에 이미 낸 결제가 있으면 그 결제다(결제일을 같은 달 안에서 옮긴 경우).
        if (
            recurring
            and not item.is_cancelled
            and any(same_slot(payment.paid_on, on) for payment in nearby)
        ):
            continue
        found[on] = Occurrence(
            on,
            item.amount,
            paid=recurring and not item.is_cancelled and on < today,
            charged=not (recurring and item.is_cancelled),
        )
    return [found[on] for on in sorted(found)]


def occurrences_between(item: ExpiryItem, start: date, end: date) -> list[date]:
    return [occurrence.on for occurrence in occurrences(item, start, end)]


def shown_on(item: ExpiryItem, occurrence: Occurrence) -> ExpiryItem:
    """그 결제일의 결제로 보이는 저장하지 않는 사본.

    화면이 날짜·D-day·상태를 그 결제일 기준으로 계산하게 한다. 금액은 지난 결제면 그때
    금액, 일어나지 않는 결제(해지한 구독의 끝나는 날)면 비워서 목록 합계가 통계와 같다.

    Args:
        item: 항목.
        occurrence: 보여 줄 결제일.

    Returns:
        날짜·금액·결제 여부를 바꾼 사본.
    """
    shown = copy.copy(item)
    shown.expiry_date = occurrence.on
    shown.shown_paid = occurrence.paid
    shown.amount = occurrence.amount if occurrence.charged else None
    return shown


def place_in_month(items, month_start: date, month_end: date) -> list[ExpiryItem]:
    """각 항목을 그 달의 결제일로 펼친다. 그 달에 결제가 없는 항목은 빠진다.

    Args:
        items: 항목들(`with_payments`로 결제 기록을 붙여 두면 쿼리가 줄어든다).
        month_start: 달의 첫날.
        month_end: 다음 달의 첫날.

    Returns:
        날짜순 사본 목록.
    """
    entries = [
        shown_on(item, occurrence)
        for item in items
        for occurrence in occurrences(item, month_start, month_end)
    ]
    entries.sort(key=lambda entry: (entry.expiry_date, entry.id))
    return entries
