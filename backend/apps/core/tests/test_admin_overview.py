from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.billing.models import Payment, Subscription
from apps.core.services import get_admin_overview
from apps.items.models import ExpiryItem
from apps.support.models import Inquiry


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


class TestAdminOverviewAPI:
    @pytest.mark.django_db
    def test_staff_can_view_overview(self, staff_client, staff_user):
        response = staff_client.get("/api/v1/admin/overview/")

        assert response.status_code == 200
        # staff_user 본인 1명은 항상 집계에 잡힌다.
        assert response.data["users"]["total"] == 1

    @pytest.mark.django_db
    def test_non_staff_is_forbidden(self, db):
        user = User.objects.create_user(
            email="normal@example.com", password="a-strong-pass-1", name="일반유저"
        )
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get("/api/v1/admin/overview/")

        assert response.status_code == 403


class TestGetAdminOverview:
    @pytest.mark.django_db
    def test_counts_users_without_a_subscription_row_as_free(self, db):
        # 방금 가입한 사용자는 구독 행이 없다(처음 조회할 때 생긴다).
        User.objects.create_user(
            email="fresh@example.com", password="a-strong-pass-1", name="새유저"
        )

        overview = get_admin_overview()

        assert overview["subscriptions"]["by_plan"]["free"] == 1
        assert overview["subscriptions"]["by_plan"]["basic"] == 0

    @pytest.mark.django_db
    def test_sums_only_succeeded_payments_as_revenue(self, db):
        user = User.objects.create_user(
            email="payer@example.com", password="a-strong-pass-1", name="결제자"
        )
        subscription = Subscription.objects.create(user=user, plan=Subscription.Plan.BASIC)
        Payment.objects.create(
            subscription=subscription,
            amount=4900,
            status=Payment.Status.SUCCEEDED,
            order_id="order-ok",
            paid_at=date.today(),
        )
        Payment.objects.create(
            subscription=subscription,
            amount=9900,
            status=Payment.Status.FAILED,
            order_id="order-fail",
        )

        overview = get_admin_overview()

        assert overview["revenue"]["total"] == 4900

    @pytest.mark.django_db
    def test_counts_failed_payments_from_the_last_seven_days(self, db):
        user = User.objects.create_user(
            email="payer@example.com", password="a-strong-pass-1", name="결제자"
        )
        subscription = Subscription.objects.create(user=user, plan=Subscription.Plan.FREE)
        recent = Payment.objects.create(
            subscription=subscription, amount=4900, status=Payment.Status.FAILED, order_id="f-new"
        )
        old = Payment.objects.create(
            subscription=subscription, amount=4900, status=Payment.Status.FAILED, order_id="f-old"
        )
        Payment.objects.filter(pk=old.pk).update(created_at=recent.created_at - timedelta(days=7))
        Payment.objects.create(
            subscription=subscription,
            amount=4900,
            status=Payment.Status.REFUNDED,
            order_id="refunded",
            paid_at=recent.created_at,
        )

        # created_at은 UTC로 저장된다. .date()로 자르면 한국 시간 0~9시에 하루 전 날짜가 된다.
        overview = get_admin_overview(today=timezone.localdate(recent.created_at))

        assert overview["payments"]["failed_recent"] == 1
        # 환불한 결제는 매출에서 빠진다.
        assert overview["revenue"]["total"] == 0

    @pytest.mark.django_db
    def test_counts_items_across_all_users(self, db):
        user = User.objects.create_user(
            email="owner@example.com", password="a-strong-pass-1", name="테스트"
        )
        ExpiryItem.objects.create(user=user, title="구독", expiry_date="2026-12-01")

        overview = get_admin_overview()

        assert overview["items"]["total"] == 1

    @pytest.mark.django_db
    def test_counts_inactive_users(self, db):
        User.objects.create_user(email="active@example.com", name="활성")
        User.objects.create_user(email="inactive@example.com", name="비활성", is_active=False)

        overview = get_admin_overview()

        assert overview["users"]["inactive"] == 1

    @pytest.mark.django_db
    def test_counts_only_unanswered_inquiries(self, db):
        user = User.objects.create_user(email="asker@example.com", name="문의자")
        Inquiry.objects.create(user=user, category="bug", title="미답변", content="내용")
        Inquiry.objects.create(
            user=user, category="bug", title="답변됨", content="내용", is_answered=True
        )

        overview = get_admin_overview()

        assert overview["inquiries"]["unanswered"] == 1

    @pytest.mark.django_db
    def test_counts_admin_granted_plans_and_those_expiring_soon(self, db):
        today = date(2026, 10, 13)

        def grant(email: str, period_end: date | None, *, granted: bool = True) -> None:
            user = User.objects.create_user(email=email, name="회원")
            Subscription.objects.create(
                user=user,
                plan=Subscription.Plan.PRO,
                is_admin_granted=granted,
                current_period_end=period_end,
            )

        grant("soon@example.com", today + timedelta(days=7))
        grant("later@example.com", today + timedelta(days=8))
        grant("forever@example.com", None)
        # 결제 중인 구독의 다음 결제일은 부여 만료가 아니다.
        grant("paying@example.com", today + timedelta(days=1), granted=False)

        overview = get_admin_overview(today=today)

        assert overview["subscriptions"]["admin_granted"] == 3
        assert overview["subscriptions"]["grants_expiring_soon"] == 1
