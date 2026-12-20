from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.billing.models import Payment, Subscription
from apps.billing.services import get_item_limit
from apps.core.models import AdminActionLog


@pytest.fixture
def staff_user(db):
    return User.objects.create_user(
        email="staff@example.com", password="a-strong-pass-1", name="관리자", is_staff=True
    )


@pytest.fixture
def staff_client(staff_user):
    client = APIClient()
    client.force_authenticate(user=staff_user)
    return client


@pytest.fixture
def asker(db):
    return User.objects.create_user(
        email="payer@example.com", password="a-strong-pass-1", name="결제자"
    )


@pytest.fixture
def payment(asker):
    subscription = Subscription.objects.create(user=asker, plan=Subscription.Plan.BASIC)
    return Payment.objects.create(
        subscription=subscription,
        amount=4900,
        status=Payment.Status.SUCCEEDED,
        order_id="order-1",
    )


class TestAdminPaymentListAPI:
    @pytest.mark.django_db
    def test_staff_can_list_all_payments(self, staff_client, payment):
        response = staff_client.get("/api/v1/billing/admin/payments/")

        assert response.status_code == 200
        assert response.data["results"][0]["id"] == payment.id
        assert response.data["results"][0]["user_email"] == payment.subscription.user.email
        assert response.data["results"][0]["plan"] == "basic"

    @pytest.mark.django_db
    def test_non_staff_is_forbidden(self, asker, payment):
        client = APIClient()
        client.force_authenticate(user=asker)

        response = client.get("/api/v1/billing/admin/payments/")

        assert response.status_code == 403


class TestAdminPaymentFilters:
    @pytest.fixture
    def payments(self, asker, payment):
        other = User.objects.create_user(
            email="other@example.com", password="a-strong-pass-1", name="다른 회원"
        )
        other_sub = Subscription.objects.create(user=other, plan=Subscription.Plan.FREE)
        failed = Payment.objects.create(
            subscription=other_sub, amount=9900, status=Payment.Status.FAILED, order_id="order-2"
        )
        return payment, failed

    @pytest.mark.django_db
    def test_filters_by_status(self, staff_client, payments):
        _, failed = payments

        response = staff_client.get("/api/v1/billing/admin/payments/?status=failed")

        assert [row["id"] for row in response.data["results"]] == [failed.id]

    @pytest.mark.django_db
    def test_ignores_an_unknown_status(self, staff_client, payments):
        response = staff_client.get("/api/v1/billing/admin/payments/?status=bogus")

        assert response.data["count"] == 2

    @pytest.mark.django_db
    def test_searches_by_email_or_order_id(self, staff_client, payments):
        succeeded, failed = payments

        by_email = staff_client.get("/api/v1/billing/admin/payments/?search=OTHER@")
        by_order = staff_client.get("/api/v1/billing/admin/payments/?search=order-1")

        assert [row["id"] for row in by_email.data["results"]] == [failed.id]
        assert [row["id"] for row in by_order.data["results"]] == [succeeded.id]
        assert by_order.data["results"][0]["user_id"] == succeeded.subscription.user_id


class TestAdminRefundAPI:
    def _url(self, payment):
        return f"/api/v1/billing/admin/payments/{payment.id}/refund/"

    @pytest.mark.django_db
    def test_staff_can_refund_and_it_is_logged(self, staff_client, staff_user, payment):
        payment.toss_payment_key = "pk-1"
        payment.save()

        with patch("apps.billing.services.subscription.cancel_payment"):
            response = staff_client.post(
                self._url(payment), {"reason": "회원 요청", "end_plan": True}, format="json"
            )

        assert response.status_code == 200
        assert response.data["status"] == "refunded"
        assert response.data["refund_reason"] == "회원 요청"
        log = AdminActionLog.objects.get(action=AdminActionLog.Action.PAYMENT_REFUND)
        assert log.actor == staff_user
        assert log.target_user == payment.subscription.user
        assert log.summary == "4,900원 환불 · order-1 · 무료 플랜으로 전환"

    @pytest.mark.django_db
    def test_requires_a_reason(self, staff_client, payment):
        response = staff_client.post(self._url(payment), {"reason": ""}, format="json")

        assert response.status_code == 400

    @pytest.mark.django_db
    def test_rejects_a_payment_that_cannot_be_refunded_without_logging(self, staff_client, payment):
        # 토스 결제 키가 없는 결제(테스트 데이터 등)는 환불할 수 없다.
        response = staff_client.post(self._url(payment), {"reason": "사유"}, format="json")

        assert response.status_code == 400
        assert not AdminActionLog.objects.exists()

    @pytest.mark.django_db
    def test_non_staff_is_forbidden(self, asker, payment):
        client = APIClient()
        client.force_authenticate(user=asker)

        response = client.post(self._url(payment), {"reason": "사유"}, format="json")

        assert response.status_code == 403


class TestAdminGrantPlanAPI:
    def _url(self, user):
        return f"/api/v1/billing/admin/users/{user.id}/subscription/"

    @pytest.mark.django_db
    def test_staff_can_grant_a_paid_plan_without_payment(self, staff_client, asker):
        response = staff_client.patch(self._url(asker), {"plan": "pro"}, format="json")

        assert response.status_code == 200
        assert response.data["plan"] == "pro"
        assert response.data["is_admin_granted"] is True
        assert response.data["current_period_end"] is None
        subscription = Subscription.objects.get(user=asker)
        assert subscription.plan == Subscription.Plan.PRO
        assert not Payment.objects.exists()

    @pytest.mark.django_db
    def test_grant_can_have_an_end_date(self, staff_client, asker):
        period_end = timezone.localdate() + timedelta(days=90)

        response = staff_client.patch(
            self._url(asker), {"plan": "basic", "period_end": str(period_end)}, format="json"
        )

        assert response.status_code == 200
        assert Subscription.objects.get(user=asker).current_period_end == period_end

    @pytest.mark.django_db
    def test_rejects_an_end_date_in_the_past(self, staff_client, asker):
        yesterday = timezone.localdate() - timedelta(days=1)

        response = staff_client.patch(
            self._url(asker), {"plan": "pro", "period_end": str(yesterday)}, format="json"
        )

        assert response.status_code == 400
        assert not Subscription.objects.filter(user=asker, plan="pro").exists()

    @pytest.mark.django_db
    def test_setting_free_clears_the_grant(self, staff_client, asker):
        Subscription.objects.create(
            user=asker,
            plan=Subscription.Plan.PRO,
            is_admin_granted=True,
            current_period_end=timezone.localdate() + timedelta(days=30),
        )

        response = staff_client.patch(self._url(asker), {"plan": "free"}, format="json")

        assert response.status_code == 200
        subscription = Subscription.objects.get(user=asker)
        assert subscription.plan == Subscription.Plan.FREE
        assert subscription.is_admin_granted is False
        assert subscription.current_period_end is None

    @pytest.mark.django_db
    def test_rejects_an_unknown_plan(self, staff_client, asker):
        response = staff_client.patch(self._url(asker), {"plan": "enterprise"}, format="json")

        assert response.status_code == 400

    @pytest.mark.django_db
    def test_non_staff_cannot_grant_a_plan(self, asker):
        client = APIClient()
        client.force_authenticate(user=asker)

        response = client.patch(self._url(asker), {"plan": "pro"}, format="json")

        assert response.status_code == 403
        assert not Subscription.objects.filter(user=asker, plan="pro").exists()

    @pytest.mark.django_db
    def test_returns_404_for_a_missing_user(self, staff_client):
        response = staff_client.patch(
            "/api/v1/billing/admin/users/999999/subscription/", {"plan": "pro"}, format="json"
        )

        assert response.status_code == 404

    @pytest.mark.django_db
    def test_granting_is_logged_with_who_and_what(self, staff_client, staff_user, asker):
        period_end = timezone.localdate() + timedelta(days=30)
        staff_client.patch(
            self._url(asker), {"plan": "pro", "period_end": str(period_end)}, format="json"
        )

        log = AdminActionLog.objects.get()
        assert log.action == AdminActionLog.Action.PLAN_GRANT
        assert log.actor == staff_user
        assert log.target_user == asker
        assert log.summary == f"프로 플랜 · {period_end}까지"

    @pytest.mark.django_db
    def test_saving_the_same_plan_again_is_not_logged_twice(self, staff_client, asker):
        staff_client.patch(self._url(asker), {"plan": "pro"}, format="json")
        staff_client.patch(self._url(asker), {"plan": "pro"}, format="json")

        assert AdminActionLog.objects.count() == 1

    @pytest.mark.django_db
    def test_rejected_grant_is_not_logged(self, staff_client, asker):
        yesterday = timezone.localdate() - timedelta(days=1)
        response = staff_client.patch(
            self._url(asker), {"plan": "pro", "period_end": str(yesterday)}, format="json"
        )

        assert response.status_code == 400
        assert AdminActionLog.objects.count() == 0

    @pytest.mark.django_db
    def test_granted_plan_raises_the_item_limit(self, staff_client, asker):
        staff_client.patch(self._url(asker), {"plan": "pro"}, format="json")

        assert get_item_limit(asker) is None

    @pytest.mark.django_db
    def test_user_list_shows_the_granted_plan(self, staff_client, asker):
        staff_client.patch(self._url(asker), {"plan": "basic"}, format="json")

        response = staff_client.get("/api/v1/auth/admin/users/")

        row = next(row for row in response.data["results"] if row["email"] == asker.email)
        assert row["plan"] == "basic"
        assert row["is_plan_admin_granted"] is True
        # 구독 행이 아직 없는 유저(스태프 본인)는 무료로 보인다.
        staff_row = next(row for row in response.data["results"] if row["email"] != asker.email)
        assert staff_row["plan"] == "free"
        assert staff_row["is_plan_admin_granted"] is False
