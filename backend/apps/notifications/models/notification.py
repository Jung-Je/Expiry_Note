from django.conf import settings
from django.db import models


class Notification(models.Model):
    """만료·결제 예정 등을 알리는 인앱 알림 한 건.

    (`item`, `for_date`)가 유일해서 생성 배치를 여러 번 돌려도 중복되지 않는다.

    Attributes:
        item: 만료·결제 알림만 갖는다. 문의 답변 같은 유형은 item 대신 inquiry를 채운다.
        for_date: 만들 때의 item.expiry_date. 항목을 고쳐도 "이 날짜 알림을 보냈는지"
            판단이 깨지지 않게 따로 둔다. item이 없는 유형은 비운다.
    """

    class Type(models.TextChoices):
        EXPIRY = "expiry", "만료 예정"
        PAYMENT = "payment", "결제 예정"
        INQUIRY_REPLY = "inquiry_reply", "문의 답변"
        PLAN_CHANGE = "plan_change", "요금제 변경"
        NOTICE = "notice", "공지"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    item = models.ForeignKey(
        "items.ExpiryItem",
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )
    inquiry = models.ForeignKey(
        "support.Inquiry",
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )
    type = models.CharField(max_length=20, choices=Type.choices, default=Type.EXPIRY)
    title = models.CharField(max_length=100)
    # 관리자 공지 본문까지 담는 길이.
    message = models.CharField(max_length=500)
    for_date = models.DateField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "notifications"
        verbose_name = "notification"
        verbose_name_plural = "notifications"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["item", "for_date"], name="unique_notification_per_item_date"
            )
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.for_date})"
