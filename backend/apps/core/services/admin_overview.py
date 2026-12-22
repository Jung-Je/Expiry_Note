"""관리자 대시보드(회원·구독·매출 요약) 집계.

사용자가 늘어도 쿼리 수가 고정되게 전부 DB 집계로 낸다.
"""

from datetime import date, timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Payment, Subscription
from apps.items.models import ExpiryItem
from apps.items.services.dates import add_months
from apps.support.models import Inquiry

SIGNUP_TREND_MONTHS = 6
# 관리자가 부여한 플랜이 이 일수 안에 끝나면 "곧 만료"로 센다.
GRANT_EXPIRING_SOON_DAYS = 7
# 개요의 "최근 결제 실패"를 세는 기간.
RECENT_FAILED_PAYMENT_DAYS = 7


def _monthly_signups(*, today: date) -> list[dict]:
    this_month_start = today.replace(day=1)
    range_start = add_months(this_month_start, -(SIGNUP_TREND_MONTHS - 1))

    rows = (
        User.objects.filter(date_joined__gte=range_start)
        .annotate(month=TruncMonth("date_joined"))
        .values("month")
        .annotate(count=Count("id"))
    )
    counts_by_month = {row["month"].strftime("%Y-%m"): row["count"] for row in rows}

    months = []
    for offset in range(SIGNUP_TREND_MONTHS):
        month_start = add_months(range_start, offset)
        key = month_start.strftime("%Y-%m")
        months.append({"month": key, "count": counts_by_month.get(key, 0)})
    return months


def _plan_distribution() -> dict[str, int]:
    # 구독 행이 없는 사용자(요금제 화면을 안 열어 봄)도 무료로 센다.
    sub_counts = dict(Subscription.objects.values_list("plan").annotate(count=Count("id")))
    users_without_subscription = User.objects.count() - Subscription.objects.count()
    return {
        Subscription.Plan.FREE: sub_counts.get(Subscription.Plan.FREE, 0)
        + users_without_subscription,
        Subscription.Plan.BASIC: sub_counts.get(Subscription.Plan.BASIC, 0),
        Subscription.Plan.PRO: sub_counts.get(Subscription.Plan.PRO, 0),
    }


def get_admin_overview(*, today: date | None = None) -> dict:
    # 다른 서비스처럼 TIME_ZONE(한국 시간) 기준 오늘. date.today()는 프로세스 시간대 설정에 기댄다.
    today = today or timezone.localdate()
    this_month_start = today.replace(day=1)

    users_by_source = dict(User.objects.values_list("signup_source").annotate(count=Count("id")))
    revenue = Payment.objects.filter(status=Payment.Status.SUCCEEDED).aggregate(total=Sum("amount"))
    revenue_this_month = Payment.objects.filter(
        status=Payment.Status.SUCCEEDED, paid_at__gte=this_month_start
    ).aggregate(total=Sum("amount"))

    granted = Subscription.objects.filter(is_admin_granted=True)
    failed_since = today - timedelta(days=RECENT_FAILED_PAYMENT_DAYS - 1)

    return {
        "users": {
            "total": User.objects.count(),
            "inactive": User.objects.filter(is_active=False).count(),
            "new_this_month": User.objects.filter(date_joined__gte=this_month_start).count(),
            "by_signup_source": {
                "email": users_by_source.get(User.SignupSource.EMAIL, 0),
                "kakao": users_by_source.get(User.SignupSource.KAKAO, 0),
                "google": users_by_source.get(User.SignupSource.GOOGLE, 0),
            },
            "monthly_signups": _monthly_signups(today=today),
        },
        "items": {
            "total": ExpiryItem.objects.count(),
        },
        "subscriptions": {
            "by_plan": _plan_distribution(),
            "admin_granted": granted.count(),
            # 종료일이 없는 부여(기간 제한 없음)는 만료되지 않으므로 빠진다.
            "grants_expiring_soon": granted.filter(
                current_period_end__gte=today,
                current_period_end__lte=today + timedelta(days=GRANT_EXPIRING_SOON_DAYS),
            ).count(),
        },
        "inquiries": {
            "unanswered": Inquiry.objects.filter(is_answered=False).count(),
        },
        "payments": {
            # 오늘 포함 최근 7일. 자동 갱신이 실패하면 그 회원은 이미 무료로 내려가 있다.
            "failed_recent": Payment.objects.filter(
                status=Payment.Status.FAILED, created_at__date__gte=failed_since
            ).count(),
        },
        "revenue": {
            "total": revenue["total"] or 0,
            "this_month": revenue_this_month["total"] or 0,
        },
    }
