import uuid

from django.conf import settings
from django.db import models


def _generate_customer_key() -> str:
    """토스페이먼츠 customerKey. 토스가 예측 불가능한 값을 요구해서 uuid4를 쓴다."""
    return f"user-{uuid.uuid4()}"


class Subscription(models.Model):
    """사용자 한 명의 구독 상태. 처음 조회할 때 없으면 무료 플랜으로 만든다.

    Attributes:
        status: ACTIVE는 무료이거나 다음 결제일에 자동 갱신되는 유료. CANCELED는 해지
            신청한 상태로 current_period_end까지 지금 플랜이 유지되고 그 뒤 무료가 된다.
        customer_key: 토스 customerKey. 사용자마다 고정이다.
        billing_key: 카드 등록 전엔 비어 있다.
        current_period_end: 유료면 다음 결제일, 해지 예정이면 플랜이 끝나는 날.
        is_admin_granted: 관리자가 결제 없이 준 플랜인지. True면 자동 결제에서 빠지고
            current_period_end는 "이 날까지 유지"(비면 기간 제한 없음)가 된다.
    """

    class Plan(models.TextChoices):
        FREE = "free", "무료"
        BASIC = "basic", "베이직"
        PRO = "pro", "프로"

    class Status(models.TextChoices):
        ACTIVE = "active", "활성"
        CANCELED = "canceled", "해지 예정"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscription",
    )
    plan = models.CharField(max_length=20, choices=Plan.choices, default=Plan.FREE)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    customer_key = models.CharField(max_length=64, unique=True, default=_generate_customer_key)
    billing_key = models.CharField(max_length=200, blank=True)

    current_period_end = models.DateField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    is_admin_granted = models.BooleanField(default=False)
    # 다운그레이드 예약. 다음 결제일에 이 플랜으로 바꾸고 그 금액을 청구한다. 비면 예약 없음.
    pending_plan = models.CharField(max_length=20, choices=Plan.choices, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "billing"
        verbose_name = "subscription"
        verbose_name_plural = "subscriptions"

    def __str__(self) -> str:
        return f"{self.user_id} ({self.plan}/{self.status})"
