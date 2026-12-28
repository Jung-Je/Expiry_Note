from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Payment, Subscription
from apps.billing.services import (
    PLAN_MONTHLY_AMOUNT,
    PRO_ITEM_HARD_LIMIT,
    SubscriptionError,
    cancel_subscription,
    change_plan,
    describe_item_limit,
    get_item_limit,
    get_or_create_subscription,
    grant_plan,
    refund_payment,
    renew_due_subscriptions,
    start_subscription,
)
from apps.billing.services.toss import TossAPIError
from apps.notifications.models import Notification


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="owner@example.com", password="a-strong-pass-1", name="테스트"
    )


class TestGetOrCreateSubscription:
    @pytest.mark.django_db
    def test_creates_a_free_subscription_with_a_unique_customer_key(self, user):
        subscription = get_or_create_subscription(user)

        assert subscription.plan == Subscription.Plan.FREE
        assert subscription.status == Subscription.Status.ACTIVE
        assert subscription.customer_key

    @pytest.mark.django_db
    def test_returns_the_same_subscription_on_repeat_calls(self, user):
        first = get_or_create_subscription(user)
        second = get_or_create_subscription(user)

        assert first.pk == second.pk
        assert Subscription.objects.count() == 1


class TestStartSubscription:
    @pytest.mark.django_db
    def test_activates_chosen_plan_after_successful_charge(self, user):
        with (
            patch("apps.billing.services.subscription.issue_billing_key") as mock_issue,
            patch("apps.billing.services.subscription.charge_billing_key") as mock_charge,
        ):
            mock_issue.return_value = "billing-key-123"
            mock_charge.return_value = {"paymentKey": "payment-key-1"}

            subscription = start_subscription(user, auth_key="auth-key", plan=Subscription.Plan.PRO)

        assert subscription.plan == Subscription.Plan.PRO
        assert subscription.status == Subscription.Status.ACTIVE
        assert subscription.billing_key == "billing-key-123"
        assert subscription.current_period_end == timezone.localdate() + timedelta(days=30)

        payment = Payment.objects.get(subscription=subscription)
        assert payment.status == Payment.Status.SUCCEEDED
        assert payment.amount == PLAN_MONTHLY_AMOUNT[Subscription.Plan.PRO]

    @pytest.mark.django_db
    def test_rejects_starting_again_while_already_paying(self, user):
        _paying(user, Subscription.Plan.BASIC)

        with (
            patch("apps.billing.services.subscription.issue_billing_key") as mock_issue,
            patch("apps.billing.services.subscription.charge_billing_key") as mock_charge,
        ):
            with pytest.raises(SubscriptionError):
                start_subscription(user, auth_key="auth-key", plan=Subscription.Plan.PRO)

        mock_issue.assert_not_called()
        mock_charge.assert_not_called()

    @pytest.mark.django_db
    def test_rejects_free_as_a_target_plan(self, user):
        with pytest.raises(SubscriptionError):
            start_subscription(user, auth_key="auth-key", plan=Subscription.Plan.FREE)

    @pytest.mark.django_db
    def test_does_not_activate_plan_when_billing_key_issuance_fails(self, user):
        with patch("apps.billing.services.subscription.issue_billing_key") as mock_issue:
            mock_issue.side_effect = TossAPIError("인증 키가 만료되었습니다.")

            with pytest.raises(SubscriptionError):
                start_subscription(user, auth_key="expired-key", plan=Subscription.Plan.BASIC)

        subscription = get_or_create_subscription(user)
        assert subscription.plan == Subscription.Plan.FREE
        assert subscription.billing_key == ""
        assert Payment.objects.count() == 0

    @pytest.mark.django_db
    def test_keeps_billing_key_but_stays_free_when_first_charge_fails(self, user):
        # 카드 등록은 성공했으니 재시도 때 다시 등록하지 않아도 된다.
        with (
            patch("apps.billing.services.subscription.issue_billing_key") as mock_issue,
            patch("apps.billing.services.subscription.charge_billing_key") as mock_charge,
        ):
            mock_issue.return_value = "billing-key-123"
            mock_charge.side_effect = TossAPIError("카드사에서 결제를 거절했습니다.")

            with pytest.raises(SubscriptionError):
                start_subscription(user, auth_key="auth-key", plan=Subscription.Plan.BASIC)

        subscription = get_or_create_subscription(user)
        assert subscription.plan == Subscription.Plan.FREE
        assert subscription.billing_key == "billing-key-123"

        payment = Payment.objects.get(subscription=subscription)
        assert payment.status == Payment.Status.FAILED


def _paying(user, plan, *, days_left=15, pending_plan=""):
    """결제 중인 유료 구독. 다음 결제일까지 days_left일 남았다."""
    subscription = get_or_create_subscription(user)
    subscription.plan = plan
    subscription.status = Subscription.Status.ACTIVE
    subscription.billing_key = "billing-key-123"
    subscription.current_period_end = timezone.localdate() + timedelta(days=days_left)
    subscription.pending_plan = pending_plan
    subscription.save()
    return subscription


class TestChangePlan:
    @pytest.mark.django_db
    def test_upgrade_charges_the_prorated_difference_right_away(self, user):
        _paying(user, Subscription.Plan.BASIC, days_left=15)

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.return_value = {"paymentKey": "payment-key-up"}
            result = change_plan(user, plan=Subscription.Plan.PRO)

        # (9,900 - 4,900) × 15/30
        assert mock_charge.call_args.kwargs["amount"] == 2500
        assert result.plan == Subscription.Plan.PRO
        # 결제일은 그대로다. 다음 결제부터 프로 금액이 청구된다.
        assert result.current_period_end == timezone.localdate() + timedelta(days=15)
        payment = Payment.objects.get(subscription=result)
        assert payment.status == Payment.Status.SUCCEEDED
        assert payment.amount == 2500

    @pytest.mark.django_db
    def test_upgrade_difference_is_rounded_up_to_the_won(self, user):
        _paying(user, Subscription.Plan.BASIC, days_left=7)

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.return_value = {"paymentKey": "payment-key-up"}
            change_plan(user, plan=Subscription.Plan.PRO)

        # 5,000 × 7/30 = 1,166.67
        assert mock_charge.call_args.kwargs["amount"] == 1167

    @pytest.mark.django_db
    def test_upgrade_on_the_billing_date_is_not_charged_twice(self, user):
        # 결제일 당일이면 남은 기간이 없다. 그날 갱신 결제가 프로 금액으로 청구된다.
        _paying(user, Subscription.Plan.BASIC, days_left=0)

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            result = change_plan(user, plan=Subscription.Plan.PRO)

        mock_charge.assert_not_called()
        assert result.plan == Subscription.Plan.PRO

    @pytest.mark.django_db
    def test_failed_upgrade_charge_keeps_the_current_plan(self, user):
        _paying(user, Subscription.Plan.BASIC)

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.side_effect = TossAPIError("카드사에서 결제를 거절했습니다.")
            with pytest.raises(SubscriptionError):
                change_plan(user, plan=Subscription.Plan.PRO)

        subscription = get_or_create_subscription(user)
        assert subscription.plan == Subscription.Plan.BASIC
        assert Payment.objects.get(subscription=subscription).status == Payment.Status.FAILED

    @pytest.mark.django_db
    def test_downgrade_waits_for_the_next_billing_date(self, user):
        _paying(user, Subscription.Plan.PRO)

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            result = change_plan(user, plan=Subscription.Plan.BASIC)

        mock_charge.assert_not_called()
        assert result.plan == Subscription.Plan.PRO
        assert result.pending_plan == Subscription.Plan.BASIC

    @pytest.mark.django_db
    def test_choosing_the_current_plan_cancels_a_scheduled_downgrade(self, user):
        _paying(user, Subscription.Plan.PRO, pending_plan=Subscription.Plan.BASIC)

        result = change_plan(user, plan=Subscription.Plan.PRO)

        assert result.plan == Subscription.Plan.PRO
        assert result.pending_plan == ""

    @pytest.mark.django_db
    def test_rejects_changing_to_free(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.BASIC
        subscription.status = Subscription.Status.ACTIVE
        subscription.save()

        with pytest.raises(SubscriptionError):
            change_plan(user, plan=Subscription.Plan.FREE)

    @pytest.mark.django_db
    def test_rejects_changing_plan_on_a_free_subscription(self, user):
        get_or_create_subscription(user)

        with pytest.raises(SubscriptionError):
            change_plan(user, plan=Subscription.Plan.PRO)

    @pytest.mark.django_db
    def test_rejects_changing_to_the_same_plan(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.PRO
        subscription.status = Subscription.Status.ACTIVE
        subscription.save()

        with pytest.raises(SubscriptionError):
            change_plan(user, plan=Subscription.Plan.PRO)


class TestCancelSubscription:
    @pytest.mark.django_db
    def test_marks_active_paid_subscription_as_canceled(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.PRO
        subscription.status = Subscription.Status.ACTIVE
        subscription.current_period_end = timezone.localdate() + timedelta(days=10)
        subscription.save()

        result = cancel_subscription(user)

        assert result.status == Subscription.Status.CANCELED
        assert result.canceled_at is not None
        # 해지해도 이번 결제 주기까지는 지금 플랜이 유지된다.
        assert result.plan == Subscription.Plan.PRO

    @pytest.mark.django_db
    def test_cancel_drops_a_scheduled_downgrade(self, user):
        _paying(user, Subscription.Plan.PRO, pending_plan=Subscription.Plan.BASIC)

        result = cancel_subscription(user)

        assert result.pending_plan == ""

    @pytest.mark.django_db
    def test_rejects_canceling_a_free_subscription(self, user):
        get_or_create_subscription(user)

        with pytest.raises(SubscriptionError):
            cancel_subscription(user)


class TestRenewDueSubscriptions:
    @pytest.mark.django_db
    def test_charges_and_extends_active_subscriptions_due_today(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.PRO
        subscription.status = Subscription.Status.ACTIVE
        subscription.billing_key = "billing-key-123"
        subscription.current_period_end = timezone.localdate()
        subscription.save()

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.return_value = {"paymentKey": "payment-key-2"}
            renewed = renew_due_subscriptions()

        assert len(renewed) == 1
        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.PRO
        assert subscription.current_period_end == timezone.localdate() + timedelta(days=30)

        payment = Payment.objects.get(subscription=subscription, toss_payment_key="payment-key-2")
        assert payment.amount == PLAN_MONTHLY_AMOUNT[Subscription.Plan.PRO]

    @pytest.mark.django_db
    def test_renews_basic_plan_at_its_own_price(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.BASIC
        subscription.status = Subscription.Status.ACTIVE
        subscription.billing_key = "billing-key-123"
        subscription.current_period_end = timezone.localdate()
        subscription.save()

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.return_value = {"paymentKey": "payment-key-3"}
            renew_due_subscriptions()

        payment = Payment.objects.get(subscription=subscription)
        assert payment.amount == PLAN_MONTHLY_AMOUNT[Subscription.Plan.BASIC]

    @pytest.mark.django_db
    def test_applies_a_scheduled_downgrade_and_charges_its_price(self, user):
        _paying(user, Subscription.Plan.PRO, days_left=0, pending_plan=Subscription.Plan.BASIC)

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.return_value = {"paymentKey": "payment-key-4"}
            renew_due_subscriptions()

        assert (
            mock_charge.call_args.kwargs["amount"] == PLAN_MONTHLY_AMOUNT[Subscription.Plan.BASIC]
        )
        subscription = get_or_create_subscription(user)
        assert subscription.plan == Subscription.Plan.BASIC
        assert subscription.pending_plan == ""

    @pytest.mark.django_db
    def test_switching_plans_around_renewal_does_not_avoid_the_pro_price(self, user):
        # 예전엔 베이직을 결제하고 바로 프로로 올렸다가 갱신 전에 내리면 베이직 값으로 프로를
        # 계속 쓸 수 있었다.
        _paying(user, Subscription.Plan.BASIC, days_left=30)

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.return_value = {"paymentKey": "payment-key-up"}
            change_plan(user, plan=Subscription.Plan.PRO)
            change_plan(user, plan=Subscription.Plan.BASIC)

        # 올릴 때 남은 30일치 차액을 다 냈다(베이직 4,900원 + 5,000원 = 프로 한 달 값).
        assert Payment.objects.get(status=Payment.Status.SUCCEEDED).amount == 5000
        # 내리기는 예약만 돼서 이미 값을 낸 이번 주기는 프로로 남는다.
        subscription = get_or_create_subscription(user)
        assert subscription.plan == Subscription.Plan.PRO
        assert subscription.pending_plan == Subscription.Plan.BASIC

        subscription.current_period_end = timezone.localdate()
        subscription.save(update_fields=["current_period_end"])
        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.return_value = {"paymentKey": "payment-key-renew"}
            renew_due_subscriptions()

        # 갱신 때부터 베이직 값을 내고 베이직을 쓴다.
        assert (
            mock_charge.call_args.kwargs["amount"] == PLAN_MONTHLY_AMOUNT[Subscription.Plan.BASIC]
        )
        assert get_or_create_subscription(user).plan == Subscription.Plan.BASIC

    @pytest.mark.django_db
    def test_downgrades_to_free_when_renewal_charge_fails(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.PRO
        subscription.status = Subscription.Status.ACTIVE
        subscription.billing_key = "billing-key-123"
        subscription.current_period_end = timezone.localdate()
        subscription.save()

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            mock_charge.side_effect = TossAPIError("카드사에서 결제를 거절했습니다.")
            renewed = renew_due_subscriptions()

        assert renewed == []
        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.FREE
        # 카드 정보는 남겨둔다 — 다시 구독할 때 재등록 불필요.
        assert subscription.billing_key == "billing-key-123"
        notification = Notification.objects.get(user=user)
        assert notification.type == Notification.Type.PLAN_CHANGE
        assert notification.title == "프로 플랜 결제에 실패했어요"

    @pytest.mark.django_db
    def test_ignores_subscriptions_not_yet_due(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.PRO
        subscription.status = Subscription.Status.ACTIVE
        subscription.billing_key = "billing-key-123"
        subscription.current_period_end = timezone.localdate() + timedelta(days=5)
        subscription.save()

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            renewed = renew_due_subscriptions()

        mock_charge.assert_not_called()
        assert renewed == []

    @pytest.mark.django_db
    def test_downgrades_canceled_subscriptions_past_their_period_end(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.PRO
        subscription.status = Subscription.Status.CANCELED
        subscription.current_period_end = timezone.localdate() - timedelta(days=1)
        subscription.save()

        renew_due_subscriptions()

        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.FREE
        assert subscription.status == Subscription.Status.ACTIVE


class TestAdminGrantedPlan:
    @pytest.mark.django_db
    def test_granted_plan_is_never_charged_on_renewal(self, user):
        grant_plan(user, plan=Subscription.Plan.PRO, period_end=timezone.localdate())

        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            renewed = renew_due_subscriptions()

        mock_charge.assert_not_called()
        assert renewed == []
        # 종료일 당일까지는 유지된다.
        assert get_or_create_subscription(user).plan == Subscription.Plan.PRO

    @pytest.mark.django_db
    def test_granted_plan_reverts_to_free_after_its_end_date(self, user):
        subscription = grant_plan(user, plan=Subscription.Plan.PRO, period_end=timezone.localdate())
        subscription.current_period_end = timezone.localdate() - timedelta(days=1)
        subscription.save(update_fields=["current_period_end"])

        renew_due_subscriptions()

        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.FREE
        assert subscription.is_admin_granted is False
        assert subscription.current_period_end is None

    @pytest.mark.django_db
    def test_granted_plan_without_end_date_is_kept(self, user):
        grant_plan(user, plan=Subscription.Plan.BASIC)

        renew_due_subscriptions()

        assert get_or_create_subscription(user).plan == Subscription.Plan.BASIC

    @pytest.mark.django_db
    def test_user_cannot_cancel_or_change_a_granted_plan(self, user):
        grant_plan(user, plan=Subscription.Plan.BASIC)

        with pytest.raises(SubscriptionError):
            cancel_subscription(user)
        with pytest.raises(SubscriptionError):
            change_plan(user, plan=Subscription.Plan.PRO)

        assert get_or_create_subscription(user).plan == Subscription.Plan.BASIC

    @pytest.mark.django_db
    def test_granting_over_a_paying_subscription_stops_its_billing(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.BASIC
        subscription.billing_key = "billing-key-123"
        subscription.current_period_end = timezone.localdate()
        subscription.save()

        grant_plan(user, plan=Subscription.Plan.PRO)
        with patch("apps.billing.services.subscription.charge_billing_key") as mock_charge:
            renew_due_subscriptions()

        mock_charge.assert_not_called()
        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.PRO
        assert subscription.billing_key == "billing-key-123"

    @pytest.mark.django_db
    def test_paying_for_a_plan_clears_the_grant(self, user):
        grant_plan(user, plan=Subscription.Plan.BASIC)

        with (
            patch("apps.billing.services.subscription.issue_billing_key") as mock_issue,
            patch("apps.billing.services.subscription.charge_billing_key") as mock_charge,
        ):
            mock_issue.return_value = "billing-key-123"
            mock_charge.return_value = {"paymentKey": "payment-key-1"}
            subscription = start_subscription(user, auth_key="auth", plan=Subscription.Plan.PRO)

        assert subscription.is_admin_granted is False


class TestPlanChangeNotification:
    @pytest.mark.django_db
    def test_granting_a_plan_notifies_the_user(self, user):
        period_end = timezone.localdate() + timedelta(days=30)

        grant_plan(user, plan=Subscription.Plan.PRO, period_end=period_end)

        notification = Notification.objects.get(user=user)
        assert notification.type == Notification.Type.PLAN_CHANGE
        assert notification.title == "프로 플랜이 적용됐어요"
        assert str(period_end) in notification.message
        assert notification.item is None

    @pytest.mark.django_db
    def test_grant_without_end_date_says_so(self, user):
        grant_plan(user, plan=Subscription.Plan.BASIC)

        assert Notification.objects.get(user=user).message == "기간 제한 없이 이용할 수 있습니다."

    @pytest.mark.django_db
    def test_saving_the_same_grant_again_does_not_notify_twice(self, user):
        grant_plan(user, plan=Subscription.Plan.PRO)
        grant_plan(user, plan=Subscription.Plan.PRO)

        assert Notification.objects.filter(user=user).count() == 1

    @pytest.mark.django_db
    def test_setting_free_on_an_already_free_user_does_not_notify(self, user):
        grant_plan(user, plan=Subscription.Plan.FREE)

        assert not Notification.objects.filter(user=user).exists()

    @pytest.mark.django_db
    def test_downgrading_to_free_notifies_the_user(self, user):
        grant_plan(user, plan=Subscription.Plan.PRO)

        grant_plan(user, plan=Subscription.Plan.FREE)

        latest = Notification.objects.filter(user=user).first()
        assert latest.title == "무료 플랜으로 변경됐어요"

    @pytest.mark.django_db
    def test_expired_grant_notifies_the_user(self, user):
        subscription = grant_plan(user, plan=Subscription.Plan.PRO, period_end=timezone.localdate())
        subscription.current_period_end = timezone.localdate() - timedelta(days=1)
        subscription.save(update_fields=["current_period_end"])

        renew_due_subscriptions()

        latest = Notification.objects.filter(user=user).first()
        assert latest.title == "프로 플랜 이용 기간이 끝났어요"
        assert Notification.objects.filter(user=user).count() == 2


class TestDescribeItemLimit:
    @pytest.mark.django_db
    def test_free_plan_suggests_both_paid_tiers(self, user):
        limit, message = describe_item_limit(user)

        assert limit == 5
        assert "베이직" in message
        assert "프로" in message

    @pytest.mark.django_db
    def test_basic_plan_suggests_pro_only(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.BASIC
        subscription.save()

        limit, message = describe_item_limit(user)

        assert limit == 15
        # 이미 베이직이니 베이직을 업그레이드 대상으로 다시 권하면 안 된다.
        assert "베이직(" not in message
        assert "프로로 업그레이드" in message

    @pytest.mark.django_db
    def test_pro_plan_only_has_the_abuse_ceiling(self, user):
        subscription = get_or_create_subscription(user)
        subscription.plan = Subscription.Plan.PRO
        subscription.save()

        limit, message = describe_item_limit(user)

        assert limit == PRO_ITEM_HARD_LIMIT
        assert "업그레이드" not in message
        assert "1,000개" in message
        # 화면에 보이는 상한과 실제로 막는 상한이 같아야 한다.
        assert get_item_limit(user) == limit


def _paid_subscription(user, *, plan=Subscription.Plan.PRO):
    subscription = get_or_create_subscription(user)
    subscription.plan = plan
    subscription.billing_key = "billing-key-123"
    subscription.current_period_end = timezone.localdate() + timedelta(days=20)
    subscription.save()
    return subscription


def _succeeded_payment(subscription, *, order_id="order-1"):
    return Payment.objects.create(
        subscription=subscription,
        amount=9900,
        status=Payment.Status.SUCCEEDED,
        order_id=order_id,
        toss_payment_key=f"pk-{order_id}",
        paid_at=timezone.now(),
    )


class TestRefundPayment:
    @pytest.mark.django_db
    def test_refunds_and_ends_the_paid_plan(self, user):
        subscription = _paid_subscription(user)
        payment = _succeeded_payment(subscription)

        with patch("apps.billing.services.subscription.cancel_payment") as mock_cancel:
            payment, plan_ended = refund_payment(payment, reason="회원 요청", end_plan=True)

        mock_cancel.assert_called_once_with(
            payment_key="pk-order-1", cancel_reason="회원 요청", idempotency_key="refund-order-1"
        )
        assert plan_ended is True
        assert payment.status == Payment.Status.REFUNDED
        assert payment.refunded_at is not None
        assert payment.refund_reason == "회원 요청"
        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.FREE
        assert subscription.current_period_end is None
        # 다시 구독할 때 쓰도록 카드는 남긴다.
        assert subscription.billing_key == "billing-key-123"
        notification = Notification.objects.get(user=user)
        assert notification.title == "결제 9,900원이 환불됐어요"
        assert notification.message == "무료 플랜으로 전환되었습니다."

    @pytest.mark.django_db
    def test_keeps_the_plan_when_asked(self, user):
        subscription = _paid_subscription(user)
        payment = _succeeded_payment(subscription)

        with patch("apps.billing.services.subscription.cancel_payment"):
            _, plan_ended = refund_payment(payment, reason="일부 보상", end_plan=False)

        assert plan_ended is False
        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.PRO
        assert (
            Notification.objects.get(user=user).message == "이용 중인 요금제는 그대로 유지됩니다."
        )

    @pytest.mark.django_db
    def test_does_not_touch_an_admin_granted_plan(self, user):
        subscription = _paid_subscription(user)
        payment = _succeeded_payment(subscription)
        grant_plan(user, plan=Subscription.Plan.PRO)

        with patch("apps.billing.services.subscription.cancel_payment"):
            _, plan_ended = refund_payment(payment, reason="사유", end_plan=True)

        assert plan_ended is False
        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.PRO
        assert subscription.is_admin_granted is True

    @pytest.mark.django_db
    def test_rejects_a_failed_payment(self, user):
        subscription = _paid_subscription(user)
        payment = Payment.objects.create(
            subscription=subscription, amount=9900, status=Payment.Status.FAILED, order_id="f-1"
        )

        with patch("apps.billing.services.subscription.cancel_payment") as mock_cancel:
            with pytest.raises(SubscriptionError):
                refund_payment(payment, reason="사유", end_plan=True)

        mock_cancel.assert_not_called()

    @pytest.mark.django_db
    def test_keeps_the_payment_when_toss_refuses(self, user):
        subscription = _paid_subscription(user)
        payment = _succeeded_payment(subscription)

        with patch("apps.billing.services.subscription.cancel_payment") as mock_cancel:
            mock_cancel.side_effect = TossAPIError("취소할 수 없는 결제입니다.", "NOT_CANCELABLE")
            with pytest.raises(SubscriptionError):
                refund_payment(payment, reason="사유", end_plan=True)

        payment.refresh_from_db()
        assert payment.status == Payment.Status.SUCCEEDED
        subscription.refresh_from_db()
        assert subscription.plan == Subscription.Plan.PRO
        assert not Notification.objects.exists()

    @pytest.mark.django_db
    def test_records_a_payment_toss_already_canceled(self, user):
        subscription = _paid_subscription(user)
        payment = _succeeded_payment(subscription)

        with patch("apps.billing.services.subscription.cancel_payment") as mock_cancel:
            mock_cancel.side_effect = TossAPIError("이미 취소된 결제", "ALREADY_CANCELED_PAYMENT")
            payment, _ = refund_payment(payment, reason="사유", end_plan=True)

        assert payment.status == Payment.Status.REFUNDED

    @pytest.mark.django_db
    def test_a_stale_copy_cannot_refund_twice(self, user):
        subscription = _paid_subscription(user)
        payment = _succeeded_payment(subscription)
        stale_copy = Payment.objects.get(pk=payment.pk)

        with patch("apps.billing.services.subscription.cancel_payment") as mock_cancel:
            refund_payment(payment, reason="사유", end_plan=True)
            mock_cancel.side_effect = TossAPIError("이미 취소된 결제", "ALREADY_CANCELED_PAYMENT")
            with pytest.raises(SubscriptionError):
                refund_payment(stale_copy, reason="사유", end_plan=True)

        assert Notification.objects.filter(user=user).count() == 1
