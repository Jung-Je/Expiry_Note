"""관리자가 요금제를 바꿨을 때 보내는 인앱 알림. 항목과 무관해서 item/for_date는 비운다."""

from apps.billing.models import Subscription
from apps.notifications.models import Notification


def notify_plan_granted(subscription: Subscription) -> None:
    """관리자가 플랜을 부여했거나 무료로 내린 직후."""
    plan_label = subscription.get_plan_display()
    if subscription.plan == Subscription.Plan.FREE:
        title = "무료 플랜으로 변경됐어요"
        message = "관리자가 요금제를 변경했습니다."
    elif subscription.current_period_end:
        title = f"{plan_label} 플랜이 적용됐어요"
        message = f"{subscription.current_period_end}까지 이용할 수 있습니다."
    else:
        title = f"{plan_label} 플랜이 적용됐어요"
        message = "기간 제한 없이 이용할 수 있습니다."

    Notification.objects.create(
        user=subscription.user,
        type=Notification.Type.PLAN_CHANGE,
        title=title,
        message=message,
    )


def notify_granted_plan_expired(subscription: Subscription, *, expired_plan_label: str) -> None:
    """관리자가 정한 종료일이 지나 스케줄러가 무료로 되돌린 직후."""
    Notification.objects.create(
        user=subscription.user,
        type=Notification.Type.PLAN_CHANGE,
        title=f"{expired_plan_label} 플랜 이용 기간이 끝났어요",
        message="무료 플랜으로 전환되었습니다.",
    )


def notify_renewal_failed(subscription: Subscription, *, failed_plan_label: str) -> None:
    """자동 갱신 결제가 실패해 스케줄러가 무료로 내린 직후."""
    Notification.objects.create(
        user=subscription.user,
        type=Notification.Type.PLAN_CHANGE,
        title=f"{failed_plan_label} 플랜 결제에 실패했어요",
        message="무료 플랜으로 전환되었습니다. 요금제 화면에서 다시 구독할 수 있습니다.",
    )


def notify_payment_refunded(subscription: Subscription, *, amount: int, plan_ended: bool) -> None:
    """관리자가 결제를 환불한 직후. 플랜을 같이 내렸는지에 따라 문구가 다르다."""
    message = (
        "무료 플랜으로 전환되었습니다." if plan_ended else "이용 중인 요금제는 그대로 유지됩니다."
    )
    Notification.objects.create(
        user=subscription.user,
        type=Notification.Type.PLAN_CHANGE,
        title=f"결제 {amount:,}원이 환불됐어요",
        message=message,
    )
