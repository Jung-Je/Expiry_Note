"""일정 화면용 — 사용자의 만료 항목을 월 단위 달력 형태로 보여준다."""

from datetime import date
from itertools import groupby

from apps.items.models import ExpiryItem
from apps.items.services.dates import add_months
from apps.items.services.occurrences import occurring_between, place_in_month, with_payments


def get_monthly_calendar(user, *, year: int, month: int) -> dict:
    """그 달에 결제(만료)가 일어나는 날짜별 항목.

    매월/매년 항목은 결제가 일어나는 날마다 그 날짜로 보이게 나온다
    (services/occurrences.py의 `place_in_month`).
    """
    month_start = date(year, month, 1)
    month_end = add_months(month_start, 1)

    candidates = with_payments(
        ExpiryItem.objects.filter(user=user)
        .filter(occurring_between(month_start, month_end))
        .distinct(),
        month_start,
        month_end,
    )

    entries = place_in_month(candidates, month_start, month_end)

    days = [
        {"date": day, "items": list(day_items)}
        for day, day_items in groupby(entries, key=lambda item: item.expiry_date)
    ]

    return {"year": year, "month": month, "days": days}
