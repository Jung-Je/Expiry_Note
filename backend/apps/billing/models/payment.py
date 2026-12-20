from django.db import models

from apps.billing.models.subscription import Subscription


class Payment(models.Model):
    """구독 결제 시도 한 건. 결제 내역용으로 성공과 실패를 모두 기록한다.

    Attributes:
        toss_payment_key: 토스 결제 키. 성공한 결제만 채워진다. 환불할 때 쓴다.
        refunded_at: 관리자가 전액 환불한 시각. 환불하면 status가 REFUNDED로 바뀐다.
    """

    class Status(models.TextChoices):
        SUCCEEDED = "succeeded", "성공"
        FAILED = "failed", "실패"
        REFUNDED = "refunded", "환불"

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.CASCADE,
        related_name="payments",
    )
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices)

    order_id = models.CharField(max_length=64, unique=True)
    toss_payment_key = models.CharField(max_length=200, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)

    paid_at = models.DateTimeField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    refund_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "billing"
        verbose_name = "payment"
        verbose_name_plural = "payments"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.order_id} ({self.status})"
