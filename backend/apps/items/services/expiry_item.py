"""만료 항목 목록의 필터링.

생성·수정·삭제는 serializer와 뷰가 맡고, 여기엔 여러 쿼리 파라미터를 계산된 status와
조합하는 필터만 둔다.
"""

from datetime import date as date_type
from datetime import timedelta

from django.db.models import QuerySet
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.items.models import UPCOMING_WITHIN_DAYS, URGENT_WITHIN_DAYS, ExpiryItem
from apps.items.models.expiry_item import MAX_DATE_YEAR, MIN_DATE_YEAR
from apps.items.services.dates import add_months
from apps.items.services.occurrences import (
    occurrences_between,
    occurring_between,
    with_payments,
)


def _parse_date(value: str) -> date_type | None:
    # 형식은 맞는데 없는 날짜("2026-13-45")는 ValueError라 None과 같이 무시한다.
    try:
        return parse_date(value)
    except ValueError:
        return None


def parse_month(value: str | None) -> date_type | None:
    """`YYYY-MM`을 그 달 1일로 바꾼다.

    9999-12 같은 값으로 다음 달(10000년)을 계산하다 500이 나지 않게 범위 밖 연도는 거른다.

    Args:
        value: "YYYY-MM" 문자열.

    Returns:
        그 달 1일. 형식이 틀리거나 연도가 범위 밖이면 None(필터 무시).
    """
    month_start = _parse_date(f"{value}-01") if value else None
    if month_start is None or not MIN_DATE_YEAR <= month_start.year <= MAX_DATE_YEAR:
        return None
    return month_start


def filter_items(
    queryset: QuerySet[ExpiryItem],
    *,
    category: str | None = None,
    status: str | None = None,
    search: str | None = None,
    date: str | None = None,
    month: str | None = None,
) -> QuerySet[ExpiryItem]:
    """목록 쿼리 파라미터로 항목을 거른다. 알 수 없거나 잘못된 값은 무시한다.

    Args:
        queryset: 사용자의 항목 쿼리셋.
        category: 카테고리 값.
        status: expired/urgent/upcoming/normal.
        search: 제목 검색어.
        date: "YYYY-MM-DD". 그 날이 만료일인 항목.
        month: "YYYY-MM". 그 달에 결제(만료)가 있는 항목. 매월/매년 항목은 다음
            결제일이 다른 달이어도 그 달에 결제가 있으면 들어간다(대시보드 "이번 달 예정
            금액"과 같은 기준).

    Returns:
        걸러진 쿼리셋.
    """
    if category:
        queryset = queryset.filter(category=category)

    if search:
        queryset = queryset.filter(title__icontains=search)

    if date:
        parsed_date = _parse_date(date)
        if parsed_date:
            queryset = queryset.filter(expiry_date=parsed_date)

    if month:
        month_start = parse_month(month)
        if month_start:
            month_end = add_months(month_start, 1)
            candidates = with_payments(
                queryset.filter(occurring_between(month_start, month_end)).distinct(),
                month_start,
                month_end,
            )
            matching_ids = [
                item.id for item in candidates if occurrences_between(item, month_start, month_end)
            ]
            queryset = queryset.filter(id__in=matching_ids)

    if status:
        today = timezone.localdate()
        urgent_by = today + timedelta(days=URGENT_WITHIN_DAYS)
        upcoming_by = today + timedelta(days=UPCOMING_WITHIN_DAYS)

        if status == ExpiryItem.Status.EXPIRED:
            queryset = queryset.filter(expiry_date__lt=today)
        elif status == ExpiryItem.Status.URGENT:
            queryset = queryset.filter(expiry_date__gte=today, expiry_date__lte=urgent_by)
        elif status == ExpiryItem.Status.UPCOMING:
            queryset = queryset.filter(expiry_date__gt=urgent_by, expiry_date__lte=upcoming_by)
        elif status == ExpiryItem.Status.NORMAL:
            queryset = queryset.filter(expiry_date__gt=upcoming_by)

    return queryset
