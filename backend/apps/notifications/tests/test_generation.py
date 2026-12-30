from datetime import date, timedelta

import pytest

from apps.accounts.models import User
from apps.items.models import ExpiryItem
from apps.notifications.models import Notification
from apps.notifications.services.generation import generate_due_notifications

TODAY = date(2026, 8, 21)


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="owner@example.com", password="a-strong-pass-1", name="테스트"
    )


def _make_item(user, *, title="test", days_from_today, notify_days_before=7, **kwargs):
    return ExpiryItem.objects.create(
        user=user,
        title=title,
        expiry_date=TODAY + timedelta(days=days_from_today),
        notify_days_before=notify_days_before,
        **kwargs,
    )


class TestGenerateDueNotifications:
    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("days", "message"),
        [(0, "구독 결제일이 오늘입니다."), (3, "구독 결제일이 3일 남았습니다.")],
    )
    def test_payment_items_talk_about_payment_not_expiry(self, user, days, message):
        _make_item(
            user,
            title="구독",
            days_from_today=days,
            category=ExpiryItem.Category.SUBSCRIPTION,
        )

        created = generate_due_notifications(today=TODAY)

        assert created[0].type == Notification.Type.PAYMENT
        assert created[0].message == message

    @pytest.mark.django_db
    def test_creates_notification_when_days_until_matches_notify_days_before(self, user):
        item = _make_item(user, days_from_today=7, notify_days_before=7)

        created = generate_due_notifications(today=TODAY)

        assert len(created) == 1
        assert created[0].item_id == item.id
        assert created[0].user_id == user.id
        assert created[0].for_date == item.expiry_date

    @pytest.mark.django_db
    def test_does_not_create_when_days_until_does_not_match(self, user):
        _make_item(user, days_from_today=10, notify_days_before=7)

        created = generate_due_notifications(today=TODAY)

        assert created == []
        assert Notification.objects.count() == 0

    @pytest.mark.django_db
    def test_notify_on_expiry_day_itself(self, user):
        item = _make_item(user, days_from_today=0, notify_days_before=0)

        created = generate_due_notifications(today=TODAY)

        assert len(created) == 1
        assert "오늘 만료" in created[0].message
        assert item.id == created[0].item_id

    @pytest.mark.django_db
    def test_ignores_already_expired_items(self, user):
        _make_item(user, days_from_today=-3, notify_days_before=0)

        created = generate_due_notifications(today=TODAY)

        assert created == []

    @pytest.mark.django_db
    def test_is_idempotent(self, user):
        _make_item(user, days_from_today=7, notify_days_before=7)

        first_run = generate_due_notifications(today=TODAY)
        second_run = generate_due_notifications(today=TODAY)

        assert len(first_run) == 1
        assert second_run == []
        assert Notification.objects.count() == 1

    @pytest.mark.django_db
    def test_skips_cancelled_items(self, user):
        _make_item(user, days_from_today=7, notify_days_before=7, is_cancelled=True)

        created = generate_due_notifications(today=TODAY)

        assert created == []
        assert Notification.objects.count() == 0

    @pytest.mark.django_db
    def test_classifies_subscription_as_payment_and_contract_as_expiry(self, user):
        subscription = _make_item(
            user,
            title="sub",
            days_from_today=7,
            notify_days_before=7,
            category=ExpiryItem.Category.SUBSCRIPTION,
        )
        contract = _make_item(
            user,
            title="contract",
            days_from_today=7,
            notify_days_before=7,
            category=ExpiryItem.Category.CONTRACT,
        )

        generate_due_notifications(today=TODAY)

        assert Notification.objects.get(item=subscription).type == Notification.Type.PAYMENT
        assert Notification.objects.get(item=contract).type == Notification.Type.EXPIRY


class TestCatchUpWithinNotifyWindow:
    """알림 시점이 '되는 날'을 놓쳐도, 남은 날이 알림 시점 이하면 한 번 만든다."""

    @pytest.mark.django_db
    def test_creates_when_inside_window_but_past_exact_day(self, user):
        # 7일 전 알림인데 5일 남은 시점에 처음 돈 경우(스케줄러 정지·뒤늦은 등록 등).
        _make_item(user, days_from_today=5, notify_days_before=7)

        created = generate_due_notifications(today=TODAY)

        assert len(created) == 1
        assert "5일 남았습니다" in created[0].message

    @pytest.mark.django_db
    def test_only_once_per_date_while_inside_window(self, user):
        _make_item(user, days_from_today=7, notify_days_before=7)

        generate_due_notifications(today=TODAY)
        generate_due_notifications(today=TODAY + timedelta(days=1))
        generate_due_notifications(today=TODAY + timedelta(days=3))

        assert Notification.objects.count() == 1

    @pytest.mark.django_db
    def test_monthly_item_with_notify_longer_than_february(self, user):
        # 30일 전 알림인 매월 구독이 1/31 → 2/28로 넘어간 다음 날(2/1): 27일 남아도 알림이 생긴다.
        item = ExpiryItem.objects.create(
            user=user,
            title="구독",
            expiry_date=date(2027, 2, 28),
            billing_cycle=ExpiryItem.BillingCycle.MONTHLY,
            notify_days_before=30,
        )

        created = generate_due_notifications(today=date(2027, 2, 1))

        assert [(n.item_id, n.for_date) for n in created] == [(item.id, date(2027, 2, 28))]
