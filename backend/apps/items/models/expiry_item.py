from django.conf import settings
from django.db import models
from django.utils import timezone

# 상태 구간(일). 목록 필터(services/expiry_item.py)도 이 값을 써야 표시와 어긋나지 않는다.
URGENT_WITHIN_DAYS = 7
UPCOMING_WITHIN_DAYS = 30

# 연도 오타(0202, 20266)와 범위 밖 날짜 계산을 막는다. 프론트 폼 검증과 같은 값이어야 한다.
MIN_DATE_YEAR = 2000
MAX_DATE_YEAR = 2100


class ExpiryItem(models.Model):
    """계약, 구독, 보증 등 사용자가 등록한 만료 항목 하나.

    Attributes:
        expiry_date: 1회성 항목은 만료일, 매월/매년 항목은 다음 결제일.
        amount: 결제 금액(원). 결제가 없는 항목(보증서 등)은 비워 둔다.
        notify_days_before: 만료 며칠 전부터 알림을 만들지.
        billing_cycle: 1회성/매월/매년.
        billing_day: 매월/매년 항목의 원래 결제 일. 사용자가 날짜를 바꿀 때만 다시 맞춘다.
        contract_end_date: 약정 종료일(선택). 결제일과 별개로 기록한다.
        cancel_url: 서비스의 해지 페이지 링크.
        is_cancelled: 사용자가 해지를 끝냈는지. 상세 화면의 "해지 완료" 버튼으로 바꾼다.
    """

    class Category(models.TextChoices):
        SUBSCRIPTION = "subscription", "구독"
        CONTRACT = "contract", "계약"
        WARRANTY = "warranty", "보증"
        MEMBERSHIP = "membership", "멤버십"
        INSURANCE = "insurance", "보험"
        OTHER = "other", "기타"

    class Status(models.TextChoices):
        EXPIRED = "expired", "만료됨"
        URGENT = "urgent", "임박"
        UPCOMING = "upcoming", "예정"
        NORMAL = "normal", "여유"

    class BillingCycle(models.TextChoices):
        ONE_TIME = "one_time", "1회성"
        MONTHLY = "monthly", "매월"
        YEARLY = "yearly", "매년"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="expiry_items",
    )
    title = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    expiry_date = models.DateField()
    amount = models.PositiveIntegerField(null=True, blank=True)
    memo = models.TextField(max_length=2000, blank=True)
    notify_days_before = models.PositiveSmallIntegerField(default=URGENT_WITHIN_DAYS)
    billing_cycle = models.CharField(
        max_length=20, choices=BillingCycle.choices, default=BillingCycle.ONE_TIME
    )
    # 원래 결제 일. 31일 결제가 2월에 28일로 당겨져도 3월엔 31일로 돌아오게 따로 둔다.
    billing_day = models.PositiveSmallIntegerField(null=True, blank=True)
    contract_end_date = models.DateField(null=True, blank=True)
    cancel_url = models.URLField(blank=True)
    is_cancelled = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "items"
        verbose_name = "expiry item"
        verbose_name_plural = "expiry items"
        ordering = ["expiry_date"]

    def __str__(self) -> str:
        return f"{self.title} ({self.expiry_date})"

    @property
    def days_until_expiry(self) -> int:
        return (self.expiry_date - timezone.localdate()).days

    @property
    def status(self) -> str:
        days = self.days_until_expiry
        if days < 0:
            return self.Status.EXPIRED
        if days <= URGENT_WITHIN_DAYS:
            return self.Status.URGENT
        if days <= UPCOMING_WITHIN_DAYS:
            return self.Status.UPCOMING
        return self.Status.NORMAL

    @property
    def is_paid(self) -> bool:
        """이미 낸 반복 결제인지. 화면에서 "만료됨" 대신 "결제됨"으로 보인다.

        달력·"이번 달" 목록의 사본은 결제 기록에서 왔는지(`shown_paid`)로 정한다. 그 밖엔
        다음 결제일로 넘기기 전(자정~00:05)의 지난 결제일인 진행 중인 매월/매년 항목이다.
        `status`는 그대로 "expired"다.

        Returns:
            이미 낸 결제면 True.
        """
        shown_paid = getattr(self, "shown_paid", None)
        if shown_paid is not None:
            return shown_paid
        return (
            self.billing_cycle != self.BillingCycle.ONE_TIME
            and not self.is_cancelled
            and self.days_until_expiry < 0
        )
