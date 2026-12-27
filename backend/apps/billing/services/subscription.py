"""구독 상태 관리: 카드 등록과 첫 결제, 해지, 매달 자동 갱신.

토스 호출은 트랜잭션으로 감싸지 않는다. 기다리는 동안 커넥션과 락을 붙잡고, 프로세스가
죽으면 "결제는 됐는데 기록이 없는" 상태가 생겨서 단계마다 바로 커밋한다.
"""

import uuid
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Payment, Subscription
from apps.billing.services.notification import (
    notify_granted_plan_expired,
    notify_payment_refunded,
    notify_plan_granted,
    notify_renewal_failed,
)
from apps.billing.services.toss import (
    TossAPIError,
    cancel_payment,
    charge_billing_key,
    issue_billing_key,
)

BILLING_PERIOD_DAYS = 30

# 요금제 화면 카드와 값을 맞춘다.
PAID_PLANS = {Subscription.Plan.BASIC, Subscription.Plan.PRO}

PLAN_MONTHLY_AMOUNT: dict[str, int] = {
    Subscription.Plan.BASIC: 4900,
    Subscription.Plan.PRO: 9900,
}
PLAN_ORDER_NAME: dict[str, str] = {
    Subscription.Plan.BASIC: "만료노트 베이직 월 구독",
    Subscription.Plan.PRO: "만료노트 프로 월 구독",
}
PLAN_ITEM_LIMIT: dict[str, int | None] = {
    Subscription.Plan.FREE: 5,
    Subscription.Plan.BASIC: 15,
    Subscription.Plan.PRO: None,
}
# 프로는 "무제한"이지만, 한 계정이 항목을 끝없이 만들어 목록·달력 계산을 무겁게 하지 못하게 막는
# 상한이다. 실제 사용으로는 닿지 않을 만큼 크게 둔다.
PRO_ITEM_HARD_LIMIT = 1000
PLAN_LABELS: dict[str, str] = {
    Subscription.Plan.FREE: "무료",
    Subscription.Plan.BASIC: "베이직",
    Subscription.Plan.PRO: "프로",
}


class SubscriptionError(Exception):
    pass


def get_or_create_subscription(user: User) -> Subscription:
    subscription, _ = Subscription.objects.get_or_create(user=user)
    return subscription


def _lock_subscription(user: User) -> Subscription:
    """구독 행을 잠가서 가져온다. transaction.atomic() 안에서 불러야 한다.

    같은 사용자의 결제 요청이 동시에 오면(더블 클릭, 탭 두 개) 둘 다 바꾸기 전 상태를 보고
    둘 다 청구할 수 있다. 잠그면 뒤 요청은 앞 요청이 끝날 때까지 기다렸다가 바뀐 상태를 본다.
    """
    get_or_create_subscription(user)
    return Subscription.objects.select_for_update().get(user=user)


def get_item_limit(user: User) -> int | None:
    """사용자가 등록할 수 있는 만료 항목 수.

    순환 import를 피하려고 개수는 apps.items가 직접 센다.

    Args:
        user: 사용자.

    Returns:
        상한. 프로면 None(제한 없음).
    """
    subscription = get_or_create_subscription(user)
    return PLAN_ITEM_LIMIT[subscription.plan]


def describe_item_limit(user: User) -> tuple[int | None, str]:
    """항목 수 상한과 상한에 닿았을 때 보여 줄 안내 문구.

    Args:
        user: 사용자.

    Returns:
        (상한, 안내 문구). 프로는 화면에 무제한으로 보이지만 남용 방지 상한
        (`PRO_ITEM_HARD_LIMIT`)을 돌려준다.
    """
    subscription = get_or_create_subscription(user)
    limit = PLAN_ITEM_LIMIT[subscription.plan]
    if limit is None:
        return (
            PRO_ITEM_HARD_LIMIT,
            f"한 계정에 등록할 수 있는 항목은 최대 {PRO_ITEM_HARD_LIMIT}개입니다. "
            "쓰지 않는 항목을 정리한 뒤 다시 시도해주세요.",
        )

    upgrade = (
        "베이직(15개) 또는 프로(무제한)로 업그레이드하면 더 등록할 수 있어요."
        if subscription.plan == Subscription.Plan.FREE
        else "프로로 업그레이드하면 무제한으로 등록할 수 있어요."
    )
    message = (
        f"{PLAN_LABELS[subscription.plan]} 플랜은 최대 {limit}개까지 등록할 수 있습니다. {upgrade}"
    )
    return limit, message


def _make_order_id() -> str:
    return f"order-{uuid.uuid4()}"


def _charge_and_record(
    subscription: Subscription, user: User, *, amount: int, order_name: str
) -> Payment:
    order_id = _make_order_id()
    try:
        result = charge_billing_key(
            billing_key=subscription.billing_key,
            customer_key=subscription.customer_key,
            amount=amount,
            order_id=order_id,
            order_name=order_name,
            customer_email=user.email,
        )
    except TossAPIError as exc:
        Payment.objects.create(
            subscription=subscription,
            amount=amount,
            status=Payment.Status.FAILED,
            order_id=order_id,
            failure_reason=str(exc),
        )
        raise SubscriptionError(str(exc)) from exc

    return Payment.objects.create(
        subscription=subscription,
        amount=amount,
        status=Payment.Status.SUCCEEDED,
        order_id=order_id,
        toss_payment_key=result.get("paymentKey", ""),
        paid_at=timezone.now(),
    )


def start_subscription(user: User, *, auth_key: str, plan: str) -> Subscription:
    """카드 등록 authKey를 빌링키로 바꾸고 첫 결제를 청구해 유료 플랜을 켠다."""
    if plan not in PAID_PLANS:
        raise SubscriptionError("올바르지 않은 요금제입니다.")

    # 청구가 실패해도 실패 기록은 남아야 해서 예외는 트랜잭션이 끝난 뒤에 던진다.
    with transaction.atomic():
        subscription = _lock_subscription(user)
        try:
            _start_locked_subscription(subscription, user, auth_key=auth_key, plan=plan)
        except SubscriptionError as exc:
            error = exc
        else:
            return subscription
    raise error


def _start_locked_subscription(
    subscription: Subscription, user: User, *, auth_key: str, plan: str
) -> None:
    # 결제 중에 다시 가입하면 이번 주기 요금이 또 청구된다. 플랜은 change_plan으로 바꾼다.
    if (
        subscription.plan in PAID_PLANS
        and subscription.status == Subscription.Status.ACTIVE
        and not subscription.is_admin_granted
    ):
        raise SubscriptionError("이미 구독 중입니다. 요금제 변경을 이용해주세요.")

    try:
        billing_key = issue_billing_key(auth_key=auth_key, customer_key=subscription.customer_key)
    except TossAPIError as exc:
        raise SubscriptionError(str(exc)) from exc

    # 결제가 실패해도 빌링키는 남겨서 재시도 때 카드를 다시 등록하지 않게 한다.
    subscription.billing_key = billing_key
    subscription.save(update_fields=["billing_key"])

    _charge_and_record(
        subscription, user, amount=PLAN_MONTHLY_AMOUNT[plan], order_name=PLAN_ORDER_NAME[plan]
    )

    subscription.plan = plan
    subscription.status = Subscription.Status.ACTIVE
    subscription.current_period_end = timezone.localdate() + timedelta(days=BILLING_PERIOD_DAYS)
    subscription.canceled_at = None
    subscription.is_admin_granted = False
    subscription.pending_plan = ""
    subscription.save(
        update_fields=[
            "plan",
            "status",
            "current_period_end",
            "canceled_at",
            "is_admin_granted",
            "pending_plan",
        ]
    )


def grant_plan(user: User, *, plan: str, period_end: date | None = None) -> Subscription:
    """관리자가 결제 없이 사용자의 플랜을 바꾼다(무료로 내리기 포함).

    유료 플랜을 주면 자동 결제에서 빠지고, 결제 중이던 구독이면 자동 결제도 멈춘다
    (billing_key는 남긴다).

    Args:
        user: 대상 사용자.
        plan: 줄 플랜.
        period_end: 이 날까지 유지. 지나면 스케줄러가 무료로 되돌린다. None이면 기간
            제한이 없다.

    Returns:
        바뀐 구독.
    """
    if plan not in Subscription.Plan.values:
        raise SubscriptionError("올바르지 않은 요금제입니다.")

    is_paid = plan in PAID_PLANS
    if is_paid and period_end is not None and period_end < timezone.localdate():
        raise SubscriptionError("종료일은 오늘 이후여야 합니다.")

    subscription = get_or_create_subscription(user)
    new_period_end = period_end if is_paid else None
    is_changed = (
        subscription.plan != plan
        or subscription.is_admin_granted != is_paid
        or subscription.current_period_end != new_period_end
    )

    subscription.plan = plan
    subscription.status = Subscription.Status.ACTIVE
    subscription.is_admin_granted = is_paid
    subscription.current_period_end = new_period_end
    subscription.canceled_at = None
    subscription.pending_plan = ""
    subscription.save(
        update_fields=[
            "plan",
            "status",
            "is_admin_granted",
            "current_period_end",
            "canceled_at",
            "pending_plan",
        ]
    )
    if is_changed:
        notify_plan_granted(subscription)
    return subscription


# 응답을 못 받는 사이 이미 취소된 경우. 토스 쪽은 환불이 끝났으니 기록만 맞춘다.
_ALREADY_CANCELED_CODE = "ALREADY_CANCELED_PAYMENT"


def refund_payment(payment: Payment, *, reason: str, end_plan: bool) -> tuple[Payment, bool]:
    """성공한 결제 한 건을 전액 환불한다.

    Args:
        payment: 환불할 결제. 성공 상태이고 토스 결제 키가 있어야 한다.
        reason: 토스에 보내는 취소 사유. 결제 기록에도 남는다.
        end_plan: True면 결제 중인 유료 구독을 바로 무료로 내린다. 관리자가 부여한
            플랜이거나 이미 무료면 아무것도 하지 않는다.

    Returns:
        (바뀐 결제, 플랜을 실제로 내렸는지).

    Raises:
        SubscriptionError: 환불할 수 없는 결제이거나 토스가 취소를 거절한 경우.
    """
    if payment.status != Payment.Status.SUCCEEDED or not payment.toss_payment_key:
        raise SubscriptionError("환불할 수 있는 결제가 아닙니다.")

    try:
        cancel_payment(
            payment_key=payment.toss_payment_key,
            cancel_reason=reason,
            idempotency_key=f"refund-{payment.order_id}",
        )
    except TossAPIError as exc:
        if exc.code != _ALREADY_CANCELED_CODE:
            raise SubscriptionError(str(exc)) from exc

    # 두 관리자가 동시에 눌러도 한 번만 바뀌고 한 번만 알림이 가게 조건부로 갱신한다.
    updated = Payment.objects.filter(pk=payment.pk, status=Payment.Status.SUCCEEDED).update(
        status=Payment.Status.REFUNDED,
        refunded_at=timezone.now(),
        refund_reason=reason,
    )
    payment.refresh_from_db()
    if not updated:
        raise SubscriptionError("이미 환불된 결제입니다.")

    subscription = payment.subscription
    plan_ended = end_plan and subscription.plan in PAID_PLANS and not subscription.is_admin_granted
    if plan_ended:
        subscription.plan = Subscription.Plan.FREE
        subscription.status = Subscription.Status.ACTIVE
        subscription.current_period_end = None
        subscription.canceled_at = None
        subscription.pending_plan = ""
        subscription.save(
            update_fields=["plan", "status", "current_period_end", "canceled_at", "pending_plan"]
        )
    notify_payment_refunded(subscription, amount=payment.amount, plan_ended=plan_ended)
    return payment, plan_ended


def _reject_if_admin_granted(subscription: Subscription) -> None:
    # 관리자가 준 플랜엔 결제 주기가 없어서 "다음 결제부터" 정책이 성립하지 않는다.
    if subscription.is_admin_granted:
        raise SubscriptionError("관리자가 부여한 플랜은 직접 변경하거나 해지할 수 없습니다.")


def upgrade_charge_amount(subscription: Subscription, plan: str) -> int:
    """더 비싼 플랜으로 올릴 때 지금 청구할 차액. 이번 주기의 남은 일수만큼 일할 계산한다.

    원 단위로 올림한다. 결제일 당일(남은 일수 0)이면 0이고, 그날 갱신 결제가 새 금액으로 청구된다.

    Args:
        subscription: 결제 중인 유료 구독.
        plan: 올릴 플랜.

    Returns:
        청구할 금액. 더 싸거나 같은 플랜이면 0.
    """
    difference = PLAN_MONTHLY_AMOUNT[plan] - PLAN_MONTHLY_AMOUNT[subscription.plan]
    if difference <= 0 or subscription.current_period_end is None:
        return 0
    remaining_days = (subscription.current_period_end - timezone.localdate()).days
    remaining_days = max(0, min(BILLING_PERIOD_DAYS, remaining_days))
    return -(-difference * remaining_days // BILLING_PERIOD_DAYS)


def change_plan(user: User, *, plan: str) -> Subscription:
    """유료 구독자가 베이직과 프로 사이에서 플랜을 바꾼다. 등록된 카드를 그대로 쓴다.

    - 올리기: 남은 기간의 차액(`upgrade_charge_amount`)을 바로 청구하고 바로 바꾼다.
      결제가 실패하면 바꾸지 않는다.
    - 내리기: 이번 주기 끝까지 지금 플랜을 유지하고, 다음 결제일에 새 플랜으로 바꿔 그
      금액을 청구한다(`pending_plan`). 바로 바꾸면 갱신 직전에만 내려 싼 값으로 비싼 플랜을
      쓸 수 있다.
    - 지금 플랜을 다시 고르면 예약된 다운그레이드를 취소한다.

    Raises:
        SubscriptionError: 바꿀 수 없는 상태이거나 차액 결제가 실패했을 때.
    """
    if plan not in PAID_PLANS:
        raise SubscriptionError("올바르지 않은 요금제입니다.")

    # start_subscription과 같은 이유로 잠그고, 예외는 트랜잭션 밖에서 던진다.
    with transaction.atomic():
        subscription = _lock_subscription(user)
        try:
            _change_locked_plan(subscription, user, plan=plan)
        except SubscriptionError as exc:
            error = exc
        else:
            return subscription
    raise error


def _change_locked_plan(subscription: Subscription, user: User, *, plan: str) -> None:
    _reject_if_admin_granted(subscription)
    if subscription.plan not in PAID_PLANS or subscription.status != Subscription.Status.ACTIVE:
        raise SubscriptionError("구독 중인 상태가 아닙니다.")

    if subscription.plan == plan:
        if not subscription.pending_plan:
            raise SubscriptionError("이미 이용 중인 요금제입니다.")
        subscription.pending_plan = ""
        subscription.save(update_fields=["pending_plan"])
        return

    if PLAN_MONTHLY_AMOUNT[plan] < PLAN_MONTHLY_AMOUNT[subscription.plan]:
        subscription.pending_plan = plan
        subscription.save(update_fields=["pending_plan"])
        return

    amount = upgrade_charge_amount(subscription, plan)
    if amount > 0:
        _charge_and_record(
            subscription, user, amount=amount, order_name=f"{PLAN_ORDER_NAME[plan]} 변경 차액"
        )
    subscription.plan = plan
    subscription.pending_plan = ""
    subscription.save(update_fields=["plan", "pending_plan"])


@transaction.atomic
def cancel_subscription(user: User) -> Subscription:
    """다음 결제부터 청구를 멈춘다. 이미 낸 이번 주기 끝까지는 지금 플랜이 유지된다."""
    subscription = _lock_subscription(user)
    _reject_if_admin_granted(subscription)
    if subscription.plan not in PAID_PLANS or subscription.status != Subscription.Status.ACTIVE:
        raise SubscriptionError("구독 중인 상태가 아닙니다.")

    subscription.status = Subscription.Status.CANCELED
    subscription.canceled_at = timezone.now()
    # 해지하면 주기 끝에 무료가 되므로 예약된 다운그레이드는 의미가 없다.
    subscription.pending_plan = ""
    subscription.save(update_fields=["status", "canceled_at", "pending_plan"])
    return subscription


@transaction.atomic
def _renew_one(subscription_id: int, today: date) -> Subscription | None:
    """구독 하나를 잠그고 갱신한다. 갱신했으면 구독을, 실패했거나 그새 바뀌었으면 None."""
    # 사용자가 그 사이 플랜을 바꾸거나 해지했을 수 있어 잠근 뒤 조건을 다시 본다.
    subscription = (
        Subscription.objects.select_for_update(of=("self",))
        .select_related("user")
        .filter(
            pk=subscription_id,
            plan__in=PAID_PLANS,
            status=Subscription.Status.ACTIVE,
            is_admin_granted=False,
            current_period_end__lte=today,
        )
        .first()
    )
    if subscription is None:
        return None
    # 예약된 다운그레이드는 새 주기가 시작하는 이 결제부터 적용한다.
    if subscription.pending_plan:
        subscription.plan = subscription.pending_plan
        subscription.pending_plan = ""
        subscription.save(update_fields=["plan", "pending_plan"])
    try:
        _charge_and_record(
            subscription,
            subscription.user,
            amount=PLAN_MONTHLY_AMOUNT[subscription.plan],
            order_name=PLAN_ORDER_NAME[subscription.plan],
        )
    except SubscriptionError:
        # 예외를 삼키므로 실패한 결제 기록은 트랜잭션과 함께 남는다.
        failed_plan_label = subscription.get_plan_display()
        subscription.plan = Subscription.Plan.FREE
        subscription.save(update_fields=["plan"])
        notify_renewal_failed(subscription, failed_plan_label=failed_plan_label)
        return None
    subscription.current_period_end = today + timedelta(days=BILLING_PERIOD_DAYS)
    subscription.save(update_fields=["current_period_end"])
    return subscription


def renew_due_subscriptions() -> list[Subscription]:
    """오늘이 결제일인 활성 구독을 갱신 청구하고, 끝난 구독은 무료로 되돌린다.

    스케줄러가 매일 부른다. 결제가 실패하면 billing_key는 남기고 바로 무료로 내린 뒤 알린다.
    """
    today = timezone.localdate()

    renewed = []
    due_ids = Subscription.objects.filter(
        plan__in=PAID_PLANS,
        status=Subscription.Status.ACTIVE,
        is_admin_granted=False,
        current_period_end__lte=today,
    ).values_list("pk", flat=True)
    for subscription_id in list(due_ids):
        subscription = _renew_one(subscription_id, today)
        if subscription is not None:
            renewed.append(subscription)

    Subscription.objects.filter(
        status=Subscription.Status.CANCELED,
        current_period_end__lte=today,
    ).update(plan=Subscription.Plan.FREE, status=Subscription.Status.ACTIVE, pending_plan="")

    # 관리자가 기간을 정해 부여한 플랜은 종료일 당일까지 유지하고 다음 날 내린다.
    expired_grants = Subscription.objects.filter(
        is_admin_granted=True,
        current_period_end__lt=today,
    ).select_related("user")
    for subscription in expired_grants:
        expired_plan_label = subscription.get_plan_display()
        subscription.plan = Subscription.Plan.FREE
        subscription.status = Subscription.Status.ACTIVE
        subscription.is_admin_granted = False
        subscription.current_period_end = None
        subscription.save(
            update_fields=["plan", "status", "is_admin_granted", "current_period_end"]
        )
        notify_granted_plan_expired(subscription, expired_plan_label=expired_plan_label)

    return renewed
