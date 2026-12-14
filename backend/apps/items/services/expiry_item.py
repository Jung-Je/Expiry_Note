"""만료 항목 목록 조회/필터링 관련 비즈니스 로직.

이 리소스의 생성/수정/삭제는 특별한 규칙 없이 단순한 row 단위 처리라 뷰(와
serializer)에 그대로 둔다. 필터링만 여러 선택적 쿼리 파라미터를 계산된
(DB에 없는) status와 조합해야 해서, 뷰에서 뽑아낼 가치가 있는 유일한
로직이다.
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
    # parse_date는 형식이 안 맞으면 None을 주지만, 형식은 맞는데 없는 날짜
    # ("2026-13-45")면 ValueError를 던진다 — 둘 다 "필터 무시"로 통일한다.
    try:
        return parse_date(value)
    except ValueError:
        return None


def parse_month(value: str | None) -> date_type | None:
    """`YYYY-MM`을 그 달 1일로. 형식이 틀리거나 항목 날짜로 받는 연도 범위 밖이면
    None(필터 무시) — 9999-12 같은 값으로 다음 달(10000년)을 계산하다 500이 나지 않게."""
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
    if category:
        queryset = queryset.filter(category=category)

    if search:
        queryset = queryset.filter(title__icontains=search)

    if date:
        # 아래의 인식 못한 category/status와 같은 "무시하고 에러 내지 않기"
        # 방식 — 형식이 잘못된 날짜는 그냥 날짜 필터를 적용하지 않을 뿐,
        # DB 레이어에서 500이 나지 않는다.
        parsed_date = _parse_date(date)
        if parsed_date:
            queryset = queryset.filter(expiry_date=parsed_date)

    if month:
        # "YYYY-MM" — 대시보드 "이번 달 예정 금액" 카드가 합산한 항목을 목록
        # 화면에서 그대로 보여주기 위한 필터. services/stats.py의 월별 합계와 같은
        # 기준: 그 달에 결제(만료)가 일어나는 항목 — 매월/매년 항목은 다음 결제일이
        # 다른 달이어도 그 달에 결제가 있으면 포함한다(services/occurrences.py).
        # 목록 화면에 그 달의 결제일로 보여주는 건 뷰가 `place_in_month`로 한다.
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
