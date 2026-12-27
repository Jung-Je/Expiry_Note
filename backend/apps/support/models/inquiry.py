from django.conf import settings
from django.db import models


class Inquiry(models.Model):
    """설정 > 도움말 및 문의 화면에서 보낸 1:1 문의.

    Attributes:
        reply: 관리자 답변. 사용자는 문의 화면에서 그대로 본다.
        is_answered: reply가 비어 있지 않은지. reply를 고칠 때 함께 갱신한다.
    """

    class Category(models.TextChoices):
        GENERAL = "general", "서비스 이용"
        BILLING = "billing", "결제/구독"
        BUG = "bug", "오류 신고"
        FEATURE = "feature", "기능 제안"
        OTHER = "other", "기타"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="inquiries",
    )
    category = models.CharField(max_length=20, choices=Category.choices)
    title = models.CharField(max_length=100)
    # 길이 제한이 없으면 한 건에 수 MB를 넣어 DB와 관리자 알림 메일을 키울 수 있다.
    content = models.TextField(max_length=5000)
    reply = models.TextField(max_length=5000, blank=True, default="")
    is_answered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "support"
        verbose_name = "inquiry"
        verbose_name_plural = "inquiries"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.get_category_display()}] {self.title}"
