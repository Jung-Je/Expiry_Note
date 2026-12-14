from datetime import date

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.items.models import ExpiryItem
from apps.items.services.recurring import advance_recurring_items
from apps.notifications.models import Notification
from apps.notifications.services import generate_due_notifications

MONTHLY = ExpiryItem.BillingCycle.MONTHLY
YEARLY = ExpiryItem.BillingCycle.YEARLY
ONE_TIME = ExpiryItem.BillingCycle.ONE_TIME


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="owner@example.com", password="a-strong-pass-1", name="테스트"
    )


def _make(user, expiry_date, cycle=MONTHLY, **kwargs):
    return ExpiryItem.objects.create(
        user=user,
        title="넷플릭스",
        expiry_date=expiry_date,
        billing_cycle=cycle,
        billing_day=kwargs.pop("billing_day", expiry_date.day),
        **kwargs,
    )


def _advance(item, today):
    advance_recurring_items(today=today)
    item.refresh_from_db()
    return item.expiry_date


@pytest.mark.django_db
class TestAdvanceRecurringItems:
    def test_keeps_date_on_billing_day(self, user):
        item = _make(user, date(2026, 12, 16))
        assert _advance(item, date(2026, 12, 16)) == date(2026, 12, 16)

    def test_moves_monthly_item_the_day_after(self, user):
        item = _make(user, date(2026, 12, 16))
        assert _advance(item, date(2026, 12, 17)) == date(2027, 1, 16)

    def test_moves_yearly_item_one_year(self, user):
        item = _make(user, date(2026, 3, 1), cycle=YEARLY)
        assert _advance(item, date(2026, 3, 2)) == date(2027, 3, 1)

    def test_leaves_one_time_and_cancelled_items(self, user):
        one_time = _make(user, date(2026, 12, 1), cycle=ONE_TIME)
        cancelled = _make(user, date(2026, 12, 1), is_cancelled=True)
        advance_recurring_items(today=date(2026, 12, 14))
        one_time.refresh_from_db()
        cancelled.refresh_from_db()
        assert one_time.expiry_date == date(2026, 12, 1)
        assert cancelled.expiry_date == date(2026, 12, 1)

    def test_catches_up_several_missed_periods(self, user):
        # 스케줄러가 몇 달 멈췄어도 오늘 이후 첫 결제일까지 한 번에 넘긴다.
        item = _make(user, date(2026, 8, 10))
        assert _advance(item, date(2026, 12, 14)) == date(2027, 1, 10)

    def test_month_end_returns_to_original_day_after_february(self, user):
        item = _make(user, date(2027, 1, 31))
        assert _advance(item, date(2027, 2, 1)) == date(2027, 2, 28)
        assert _advance(item, date(2027, 3, 1)) == date(2027, 3, 31)
        assert _advance(item, date(2027, 4, 1)) == date(2027, 4, 30)

    def test_leap_day_yearly(self, user):
        item = _make(user, date(2028, 2, 29), cycle=YEARLY)
        assert _advance(item, date(2028, 3, 1)) == date(2029, 2, 28)
        assert _advance(item, date(2029, 3, 1)) == date(2030, 2, 28)

    def test_falls_back_to_date_day_without_billing_day(self, user):
        item = _make(user, date(2026, 11, 30), billing_day=None)
        assert _advance(item, date(2026, 12, 1)) == date(2026, 12, 30)

    def test_running_twice_changes_nothing(self, user):
        item = _make(user, date(2026, 12, 16))
        _advance(item, date(2026, 12, 17))
        assert _advance(item, date(2026, 12, 17)) == date(2027, 1, 16)

    def test_does_not_touch_updated_at(self, user):
        item = _make(user, date(2026, 12, 1))
        before = item.updated_at
        advance_recurring_items(today=date(2026, 12, 14))
        item.refresh_from_db()
        assert item.updated_at == before

    def test_next_period_gets_its_own_notification(self, user):
        item = _make(user, date(2026, 12, 16), notify_days_before=3)
        generate_due_notifications(today=date(2026, 12, 13))
        advance_recurring_items(today=date(2026, 12, 17))
        generate_due_notifications(today=date(2027, 1, 13))
        assert list(
            Notification.objects.filter(item=item)
            .order_by("for_date")
            .values_list("for_date", flat=True)
        ) == [date(2026, 12, 16), date(2027, 1, 16)]

    def test_management_command(self, user):
        call_command("advance_billing_dates")


@pytest.mark.django_db
class TestBillingDayFromApi:
    @pytest.fixture
    def client(self, user):
        api_client = APIClient()
        api_client.force_authenticate(user=user)
        return api_client

    def _create(self, client, expiry_date="2027-01-31"):
        response = client.post(
            "/api/v1/items/",
            {"title": "넷플릭스", "expiry_date": expiry_date, "billing_cycle": MONTHLY},
            format="json",
        )
        assert response.status_code == 201
        return ExpiryItem.objects.get(pk=response.data["id"])

    def test_create_sets_billing_day(self, client):
        assert self._create(client).billing_day == 31

    def test_editing_other_fields_keeps_billing_day(self, client):
        # 2월에 28일로 당겨진 상태에서 폼이 같은 날짜를 다시 보내도 31일 기준은 그대로.
        item = self._create(client)
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2027, 2, 28))
        client.patch(
            f"/api/v1/items/{item.id}/",
            {"memo": "메모", "expiry_date": "2027-02-28"},
            format="json",
        )
        item.refresh_from_db()
        assert item.billing_day == 31

    def test_changing_date_resets_billing_day(self, client):
        item = self._create(client)
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2027-02-15"}, format="json")
        item.refresh_from_db()
        assert item.billing_day == 15
