from django.conf import settings
from django.db import models


class AdminActionLog(models.Model):
    """관리자 화면에서 한 작업 한 건(누가, 언제, 누구에게, 무엇을).

    관리자가 여럿이라 "이 플랜 누가 줬지?"를 나중에 확인하려고 남긴다. 추가만 하고 고치거나
    지우지 않는다.

    Attributes:
        target_user: 대상 회원. 공지처럼 대상이 없는 작업은 비운다.
        summary: 사람이 읽는 한 줄 설명(예: "프로 플랜 · 2026-12-31까지").
    """

    class Action(models.TextChoices):
        USER_DEACTIVATE = "user_deactivate", "계정 비활성화"
        USER_REACTIVATE = "user_reactivate", "계정 재활성화"
        PLAN_GRANT = "plan_grant", "요금제 변경"
        INQUIRY_REPLY = "inquiry_reply", "문의 답변"
        NOTICE_SEND = "notice_send", "공지 발송"
        PAYMENT_REFUND = "payment_refund", "결제 환불"
        USER_EMAIL_VERIFY = "user_email_verify", "이메일 인증 처리"
        PASSWORD_RESET_SEND = "password_reset_send", "비밀번호 재설정 메일 발송"

    # 계정이 지워져도 기록은 남아야 한다.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="admin_actions",
        null=True,
    )
    action = models.CharField(max_length=30, choices=Action.choices)
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="admin_actions_received",
        null=True,
        blank=True,
    )
    summary = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "core"
        verbose_name = "admin action log"
        verbose_name_plural = "admin action logs"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.get_action_display()} ({self.created_at:%Y-%m-%d %H:%M})"
