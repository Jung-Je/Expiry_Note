"""통계 화면용으로 사용자의 만료 항목을 집계한다.

개수·상태별 개수는 DB 집계로, 금액은 반복 결제를 달마다 펼쳐야 해서 Python에서 더한다.
API 뷰만 짧은 TTL 캐시(`use_cache=True`)를 쓰고, 항목을 바꾸면 뷰가
`invalidate_item_stats_cache()`로 지운다.
"""

from datetime import date, timedelta

from django.core.cache import caches
from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from apps.items.models import ExpiryItem
from apps.items.models.expiry_item import UPCOMING_WITHIN_DAYS, URGENT_WITHIN_DAYS
from apps.items.services.dates import add_months
from apps.items.services.occurrences import occurrences, with_payments

MONTHLY_AMOUNT_MONTHS_AHEAD = 6
# 쓰기 때 지우므로 TTL은 무효화를 놓쳤을 때의 안전망이다.
STATS_CACHE_TIMEOUT_SECONDS = 60


def _cache_key(user_id: int, today: date) -> str:
    return f"item_stats:{user_id}:{today.isoformat()}"


def invalidate_item_stats_cache(user_id: int, *, today: date | None = None) -> None:
    """항목을 만들거나 고치거나 지울 때 그 사용자의 오늘 통계 캐시를 지운다.

    지난 날짜의 캐시는 다시 조회되지 않고 TTL로 사라지므로 지우지 않는다.

    Args:
        user_id: 사용자 id.
        today: 기준일. 비우면 오늘.
    """
    caches["item_stats"].delete(_cache_key(user_id, today or timezone.localdate()))


def _amounts(queryset: QuerySet[ExpiryItem], *, today: date) -> tuple[list[dict], dict[str, int]]:
    """이번 달부터 6개월치 금액 합계를 달별, 카테고리별로 낸다.

    매월/매년 항목은 결제가 일어나는 달마다 더한다(지난 결제는 그때 금액). 카테고리별도
    같은 6개월치라 매월·매년 금액이 같은 무게로 더해지거나 해지한 구독이 들어가지 않는다.

    Args:
        queryset: 사용자의 항목 쿼리셋.
        today: 기준일.

    Returns:
        (달별 합계 목록, 카테고리별 합계).
    """
    this_month_start = today.replace(day=1)
    range_end = add_months(this_month_start, MONTHLY_AMOUNT_MONTHS_AHEAD)

    totals_by_month: dict[str, int] = {}
    totals_by_category: dict[str, int] = {}
    items = with_payments(
        queryset.only(
            "category", "expiry_date", "amount", "billing_cycle", "billing_day", "is_cancelled"
        ),
        this_month_start,
        range_end,
    )
    for item in items:
        for occurrence in occurrences(item, this_month_start, range_end):
            if occurrence.charged and occurrence.amount is not None:
                key = occurrence.on.strftime("%Y-%m")
                totals_by_month[key] = totals_by_month.get(key, 0) + occurrence.amount
                totals_by_category[item.category] = (
                    totals_by_category.get(item.category, 0) + occurrence.amount
                )

    months = []
    for offset in range(MONTHLY_AMOUNT_MONTHS_AHEAD):
        month_start = add_months(this_month_start, offset)
        key = month_start.strftime("%Y-%m")
        months.append({"month": key, "total_amount": totals_by_month.get(key, 0)})
    return months, totals_by_category


def _compute_item_stats(user, *, today: date) -> dict:
    queryset = ExpiryItem.objects.filter(user=user)

    monthly_amounts, amount_by_category = _amounts(queryset, today=today)
    category_counts = {
        row["category"]: row["count"]
        for row in queryset.values("category").annotate(count=Count("id"))
    }
    by_category = [
        {
            "category": choice.value,
            "label": choice.label,
            "count": category_counts.get(choice.value, 0),
            "total_amount": amount_by_category.get(choice.value, 0),
        }
        for choice in ExpiryItem.Category
    ]

    # ExpiryItem.status와 같은 날짜 구간을 DB 조건부 집계로 센다.
    urgent_cutoff = today + timedelta(days=URGENT_WITHIN_DAYS)
    upcoming_cutoff = today + timedelta(days=UPCOMING_WITHIN_DAYS)
    status_totals = queryset.aggregate(
        expired=Count("id", filter=Q(expiry_date__lt=today)),
        urgent=Count("id", filter=Q(expiry_date__gte=today, expiry_date__lte=urgent_cutoff)),
        upcoming=Count(
            "id", filter=Q(expiry_date__gt=urgent_cutoff, expiry_date__lte=upcoming_cutoff)
        ),
        normal=Count("id", filter=Q(expiry_date__gt=upcoming_cutoff)),
    )
    status_count_map = {
        ExpiryItem.Status.EXPIRED: status_totals["expired"],
        ExpiryItem.Status.URGENT: status_totals["urgent"],
        ExpiryItem.Status.UPCOMING: status_totals["upcoming"],
        ExpiryItem.Status.NORMAL: status_totals["normal"],
    }
    by_status = [
        {"status": choice.value, "label": choice.label, "count": status_count_map[choice]}
        for choice in ExpiryItem.Status
    ]
    expiring_soon_count = (
        status_count_map[ExpiryItem.Status.URGENT] + status_count_map[ExpiryItem.Status.UPCOMING]
    )

    return {
        "total_count": queryset.count(),
        "expiring_soon_count": expiring_soon_count,
        "by_category": by_category,
        "by_status": by_status,
        "monthly_amounts": monthly_amounts,
    }


def get_item_stats(user, *, today: date | None = None, use_cache: bool = False) -> dict:
    today = today or timezone.localdate()

    if not use_cache:
        return _compute_item_stats(user, today=today)

    cache = caches["item_stats"]
    key = _cache_key(user.id, today)
    cached = cache.get(key)
    if cached is not None:
        return cached

    result = _compute_item_stats(user, today=today)
    cache.set(key, result, timeout=STATS_CACHE_TIMEOUT_SECONDS)
    return result
