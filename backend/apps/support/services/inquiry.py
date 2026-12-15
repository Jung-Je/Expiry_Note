"""문의 생성.

알림 메일은 부가 기능이라 SMTP가 실패해도 문의 제출은 성공시키고 로그만 남긴다.
"""

import logging

from apps.accounts.models import User
from apps.support.models import Inquiry
from apps.support.services.email import send_inquiry_notification_email

logger = logging.getLogger(__name__)


def create_inquiry(*, user: User, category: str, title: str, content: str) -> Inquiry:
    inquiry = Inquiry.objects.create(
        user=user,
        category=category,
        title=title,
        content=content,
    )

    try:
        send_inquiry_notification_email(inquiry)
    except Exception:
        logger.exception("failed to send inquiry notification email (inquiry_id=%s)", inquiry.pk)

    return inquiry
