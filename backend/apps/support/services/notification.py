"""문의에 답변이 달렸을 때의 인앱 알림. 이메일은 일부러 보내지 않는다."""

from apps.notifications.models import Notification
from apps.support.models import Inquiry


def notify_inquiry_answered(inquiry: Inquiry) -> None:
    Notification.objects.create(
        user=inquiry.user,
        inquiry=inquiry,
        type=Notification.Type.INQUIRY_REPLY,
        title="문의하신 내용에 답변이 등록됐어요",
        message=inquiry.title,
    )
