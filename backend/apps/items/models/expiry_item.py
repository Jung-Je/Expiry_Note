from django.conf import settings
from django.db import models
from django.utils import timezone

# 만료 임박 상태를 나누는 기준(일). services/expiry_item.py의 필터 로직과
# 반드시 같은 값을 써야 목록 필터와 상세의 상태 표시가 어긋나지 않는다.
URGENT_WITHIN_DAYS = 7
UPCOMING_WITHIN_DAYS = 30

# 날짜로 받을 수 있는 연도 범위. 입력칸에서 연도를 잘못 친 값(0202년, 20266년 등)을
# 걸러내고, 월 필터·달력 조회가 범위 밖 연도로 날짜 계산을 하다 실패하지 않게 막는다.
# 프론트 폼(ItemFormPage.tsx)의 검증과 같은 값을 써야 한다.
MIN_DATE_YEAR = 2000
MAX_DATE_YEAR = 2100


class ExpiryItem(models.Model):
    """계약, 구독, 보증 등 사용자가 등록한 만료 항목 하나."""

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
    # 구독/보험 등 정기 결제 금액(원). 결제가 없는 항목(보증서 등)은 비워둔다.
    amount = models.PositiveIntegerField(null=True, blank=True)
    memo = models.TextField(blank=True)
    # 만료 며칠 전에 알림을 받을지. apps.notifications의 알림 생성 배치가
    # expiry_date - notify_days_before == 오늘 인 항목을 찾아 알림을 만든다.
    notify_days_before = models.PositiveSmallIntegerField(default=URGENT_WITHIN_DAYS)
    # 결제 주기. 구독처럼 반복 결제되는 항목인지, 보증서처럼 1회성인지 구분한다.
    billing_cycle = models.CharField(
        max_length=20, choices=BillingCycle.choices, default=BillingCycle.ONE_TIME
    )
    # 매월/매년 항목의 원래 결제일(일). 결제일이 지나 다음 주기로 넘길 때 기준이 된다 —
    # 31일 결제가 2월에 28일로 당겨져도 3월엔 다시 31일로 돌아오게 하려고 따로 둔다.
    # 사용자가 결제일을 바꿀 때만 그 날로 다시 맞춘다(serializers/expiry_item.py).
    billing_day = models.PositiveSmallIntegerField(null=True, blank=True)
    # 계약/구독의 약정 종료일. expiry_date(다음 결제일·만료일)와 별개로,
    # 위약금 없이 해지 가능한 시점 등을 기록하고 싶을 때 쓰는 선택 필드.
    contract_end_date = models.DateField(null=True, blank=True)
    # 서비스의 공식 해지/탈퇴 페이지 링크.
    cancel_url = models.URLField(blank=True)
    # 사용자가 해지 처리를 완료했는지. 목록/알림 로직에는 관여하지 않는
    # 단순 체크 상태로, 상세 화면에서 "해지 완료" 버튼으로 토글한다.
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
        """이미 낸 반복 결제인지 — 화면에서 "만료됨" 대신 "결제됨"으로 보이게 한다.

        달력·"이번 달" 목록이 펼친 사본은 결제 기록에서 왔는지로 정해진다
        (services/occurrences.py의 `shown_on`이 `shown_paid`를 붙임). 그 밖엔 다음
        결제일로 넘기기 전(자정~00:05)의 지난 결제일인 매월/매년 항목이 해당한다.
        해지한 항목의 다음 결제일은 일어나지 않는 결제라 아니다.
        `status`는 그대로 "expired"(필터·통계 기준은 바꾸지 않는다).
        """
        shown_paid = getattr(self, "shown_paid", None)
        if shown_paid is not None:
            return shown_paid
        return (
            self.billing_cycle != self.BillingCycle.ONE_TIME
            and not self.is_cancelled
            and self.days_until_expiry < 0
        )
