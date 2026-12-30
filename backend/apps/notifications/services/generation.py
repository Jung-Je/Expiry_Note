"""만료가 다가오는 항목의 인앱 알림을 만든다. 하루 한 번 돌고, 다시 돌려도 중복되지 않는다.

알림 시점이 "되는 날"만 보지 않고, 남은 날이 알림 시점 이하인데 그 날짜 알림이 없으면
만든다. 그날만 보면 스케줄러가 멈췄을 때, 알림 시점 안쪽으로 등록하거나 날짜를 바꿨을
때, 알림 시점이 결제 주기보다 길 때(30일 전 알림인 매월 항목) 놓친다.
"""

from datetime import date

from django.utils import timezone

from apps.items.models import ExpiryItem
from apps.notifications.models import Notification

# 이 유형은 알림 문구가 "결제 예정", 나머지는 "만료 예정"이다.
PAYMENT_CATEGORIES = {
    ExpiryItem.Category.SUBSCRIPTION,
    ExpiryItem.Category.INSURANCE,
    ExpiryItem.Category.MEMBERSHIP,
}


def _notification_type_for(category: str) -> str:
    return Notification.Type.PAYMENT if category in PAYMENT_CATEGORIES else Notification.Type.EXPIRY


def _message_for(item: ExpiryItem, *, days_until: int) -> str:
    if item.category in PAYMENT_CATEGORIES:
        if days_until == 0:
            return f"{item.title} 결제일이 오늘입니다."
        return f"{item.title} 결제일이 {days_until}일 남았습니다."
    if days_until == 0:
        return f"{item.title}이(가) 오늘 만료됩니다."
    return f"{item.title} 만료가 {days_until}일 남았습니다."


def generate_due_notifications(*, today: date | None = None) -> list[Notification]:
    today = today or timezone.localdate()
    created = []

    for item in ExpiryItem.objects.filter(expiry_date__gte=today, is_cancelled=False):
        days_until = (item.expiry_date - today).days
        if days_until > item.notify_days_before:
            continue

        notification, was_created = Notification.objects.get_or_create(
            item=item,
            for_date=item.expiry_date,
            defaults={
                "user": item.user,
                "type": _notification_type_for(item.category),
                "title": item.title,
                "message": _message_for(item, days_until=days_until),
            },
        )
        if was_created:
            created.append(notification)

    return created
