from datetime import date, datetime

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.items.models import BillingPayment, ExpiryItem
from apps.items.services import filter_items, get_item_stats, get_monthly_calendar
from apps.items.services.occurrences import occurrences, occurrences_between, place_in_month
from apps.items.services.recurring import advance_recurring_items, settle_past_due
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
        title=kwargs.pop("title", "넷플릭스"),
        expiry_date=expiry_date,
        billing_cycle=cycle,
        billing_day=kwargs.pop("billing_day", expiry_date.day),
        **kwargs,
    )


def _paid(item, *dates, amount=None):
    """지나간 결제 기록을 만든다."""
    for on in dates:
        BillingPayment.objects.create(
            item=item, paid_on=on, amount=item.amount if amount is None else amount
        )
    return item


def _paid_dates(item):
    return list(item.payments.values_list("paid_on", flat=True))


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

    def test_changing_date_resets_billing_day_and_keeps_payments(self, client, frozen_today):
        # 5일에 내던 구독의 다음 결제를 20일로 — 지난 5일 결제들은 그대로 남는다.
        item = _paid(self._create(client, "2027-01-05"), date(2026, 11, 5), date(2026, 12, 5))
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2027-01-20"}, format="json")
        item.refresh_from_db()
        assert item.billing_day == 20
        assert occurrences_between(item, date(2026, 11, 1), date(2027, 2, 1)) == [
            date(2026, 11, 5),
            date(2026, 12, 5),
            date(2027, 1, 20),
        ]

    def test_editing_a_not_yet_moved_item_records_its_passed_payment(self, client, frozen_today):
        # 자정~00:05(또는 스케줄러 정지) — 12/13 결제가 아직 안 넘어간 상태에서 메모만 고침.
        item = self._create(client, "2027-01-13")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 12, 13))
        client.patch(
            f"/api/v1/items/{item.id}/",
            {"memo": "메모", "expiry_date": "2026-12-13"},
            format="json",
        )
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 12, 13)]
        assert item.expiry_date == date(2027, 1, 13)

    def test_moving_a_not_yet_moved_item_keeps_its_passed_payment(self, client, frozen_today):
        item = self._create(client, "2027-01-13")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 12, 13))
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2027-01-20"}, format="json")
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 12, 13)]
        assert item.expiry_date == date(2027, 1, 20)

    def test_moving_to_an_earlier_past_day_does_not_pay_twice(self, client, frozen_today):
        # 12/3 결제가 기록되고 1/3으로 넘어간 뒤, 실제 결제일이 2일이라 12/2로 고침.
        item = _paid(self._create(client, "2027-01-03"), date(2026, 12, 3))
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2026-12-02"}, format="json")
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 12, 3)]
        assert item.expiry_date == date(2027, 1, 2)

    def test_fixing_date_of_a_long_unmoved_item_records_only_the_shown_one(
        self, client, frozen_today
    ):
        item = self._create(client, "2027-01-10")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 9, 10))
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2027-01-20"}, format="json")
        assert _paid_dates(item) == [date(2026, 9, 10)]

    def test_failed_save_leaves_no_payment(self, client, frozen_today, monkeypatch):
        item = self._create(client, "2026-12-14")

        def boom(*args, **kwargs):
            raise RuntimeError("save failed")

        monkeypatch.setattr("rest_framework.serializers.ModelSerializer.update", boom)
        with pytest.raises(RuntimeError):
            client.patch(f"/api/v1/items/{item.id}/", {"is_cancelled": True}, format="json")
        assert _paid_dates(item) == []

    def test_changing_cycle_of_an_unmoved_item_keeps_the_shown_payment(self, client, frozen_today):
        # 스케줄러가 멈춘 매월 항목(12/13 결제 안 넘어감)을 매년으로 — 12/13은 낸 결제.
        item = self._create(client, "2027-01-13")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 12, 13))
        client.patch(f"/api/v1/items/{item.id}/", {"billing_cycle": YEARLY}, format="json")
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 12, 13)]
        assert item.expiry_date == date(2027, 12, 13)

    def test_bringing_the_billing_day_forward_keeps_the_next_charge(self, client, frozen_today):
        # 11/25에 내고 다음 결제를 12/5로 당김 — 12월 결제는 그대로 잡힌다.
        item = _paid(self._create(client, "2026-12-25"), date(2026, 11, 25))
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2026-12-15"}, format="json")
        item.refresh_from_db()
        assert occurrences_between(item, date(2026, 11, 1), date(2027, 1, 1)) == [
            date(2026, 11, 25),
            date(2026, 12, 15),
        ]

    def test_monthly_to_yearly_keeps_the_first_yearly_charge(self, client, frozen_today):
        item = _paid(self._create(client, "2027-01-03"), date(2026, 12, 3))
        client.patch(f"/api/v1/items/{item.id}/", {"billing_cycle": YEARLY}, format="json")
        item.refresh_from_db()
        assert occurrences_between(item, date(2026, 12, 1), date(2027, 2, 1)) == [
            date(2026, 12, 3),
            date(2027, 1, 3),
        ]

    def test_moved_date_in_a_paid_month_is_not_recorded_later(self, user, frozen_today):
        # 12/3에 내고 다음 결제를 12/28로 옮김 — 예정에서도, 지나간 뒤 기록에서도 12월은 한 번.
        item = _paid(_make(user, date(2026, 12, 28), amount=10000), date(2026, 12, 3))
        stats = get_item_stats(user, today=frozen_today)["monthly_amounts"]
        assert stats[0]["total_amount"] == 10000
        advance_recurring_items(today=date(2026, 12, 29))
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 12, 3)]
        assert item.expiry_date == date(2027, 1, 28)

    def test_cancelling_from_the_form_with_the_same_date_matches_the_button(
        self, client, frozen_today
    ):
        # 폼은 날짜를 늘 같이 보낸다 — 날짜가 그대로면 해지 버튼과 같게 처리.
        item = self._create(client, "2027-01-13")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 12, 13))
        client.patch(
            f"/api/v1/items/{item.id}/",
            {"is_cancelled": True, "expiry_date": "2026-12-13"},
            format="json",
        )
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 12, 13)]
        assert item.expiry_date == date(2027, 1, 13)

    def test_editing_an_unmoved_item_in_a_paid_month_does_not_pay_twice(self, client, frozen_today):
        # 12/3에 내고 다음 결제를 12/13으로 옮겼는데 넘기기 전에 메모만 고침.
        item = _paid(self._create(client, "2027-01-13"), date(2026, 12, 3))
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 12, 13))
        client.patch(f"/api/v1/items/{item.id}/", {"memo": "메모"}, format="json")
        assert _paid_dates(item) == [date(2026, 12, 3)]

    def test_correcting_an_unmoved_date_to_an_earlier_month_records_one(self, client, frozen_today):
        # 넘기기 전인 12/13을 "실제론 30일 결제"라며 11/30으로 고침 — 결제는 하나.
        item = self._create(client, "2027-01-13")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 12, 13))
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2026-11-30"}, format="json")
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 11, 30)]
        assert item.expiry_date == date(2026, 12, 30)

    def test_cancel_with_cycle_change_records_only_the_shown_payment(self, client, frozen_today):
        item = self._create(client, "2027-01-10")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 9, 10))
        client.patch(
            f"/api/v1/items/{item.id}/",
            {"billing_cycle": YEARLY, "is_cancelled": True, "expiry_date": "2026-09-10"},
            format="json",
        )
        assert _paid_dates(item) == [date(2026, 9, 10)]

    def test_yearly_correction_to_another_month_is_a_new_payment(self, user, frozen_today):
        # 정한 규칙: 같은 결제인지는 달(年月)로만 본다. 2025-12-20에 낸 매년 항목을
        # 2026-01-05(지난 날)로 고치면 정정인지 새 결제인지 알 수 없어 새 결제로 기록한다
        # (막으면 매월 → 매년으로 바꾼 뒤 첫 매년 결제가 숨는다).
        item = _paid(_make(user, date(2026, 1, 5), cycle=YEARLY), date(2025, 12, 20))
        settle_past_due(item, record_entered=True, today=date(2026, 1, 10))
        assert _paid_dates(item) == [date(2025, 12, 20), date(2026, 1, 5)]

    def test_cancel_and_quick_undo_keeps_payments(self, client, frozen_today):
        item = _paid(self._create(client, "2027-01-08"), date(2026, 12, 8))
        client.patch(f"/api/v1/items/{item.id}/", {"is_cancelled": True}, format="json")
        client.patch(f"/api/v1/items/{item.id}/", {"is_cancelled": False}, format="json")
        item.refresh_from_db()
        assert item.expiry_date == date(2027, 1, 8)
        assert _paid_dates(item) == [date(2026, 12, 8)]

    def test_cancelling_on_the_billing_day_stops_that_renewal(self, client, frozen_today):
        # 결제일 알림을 받고 그날 해지 — 갱신 전에 막은 것으로 본다.
        item = self._create(client, "2026-12-14")
        client.patch(f"/api/v1/items/{item.id}/", {"is_cancelled": True}, format="json")
        item.refresh_from_db()
        assert _paid_dates(item) == []
        assert item.expiry_date == date(2026, 12, 14)

    def test_moving_next_date_within_a_paid_month_does_not_charge_twice(self, client, frozen_today):
        # 12/3에 내고 1/3으로 넘어간 뒤 다음 결제를 12/20으로 고침 — 12월은 한 번.
        item = _paid(self._create(client, "2027-01-03"), date(2026, 12, 3))
        client.patch(f"/api/v1/items/{item.id}/", {"expiry_date": "2026-12-20"}, format="json")
        item.refresh_from_db()
        assert occurrences_between(item, date(2026, 12, 1), date(2027, 2, 1)) == [
            date(2026, 12, 3),
            date(2027, 1, 20),
        ]

    def test_creating_with_a_past_date_records_only_that_payment(self, client, frozen_today):
        item = self._create(client, "2025-06-01")
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2025, 6, 1)]
        assert item.expiry_date == date(2027, 1, 1)

    def test_switching_past_one_time_item_to_monthly_records_nothing(self, client, frozen_today):
        response = client.post(
            "/api/v1/items/",
            {"title": "보증", "expiry_date": "2025-06-01", "billing_cycle": ONE_TIME},
            format="json",
        )
        item = ExpiryItem.objects.get(pk=response.data["id"])
        client.patch(f"/api/v1/items/{item.id}/", {"billing_cycle": MONTHLY}, format="json")
        advance_recurring_items(today=frozen_today)
        item.refresh_from_db()
        assert _paid_dates(item) == []
        assert item.expiry_date == date(2027, 1, 1)

    def test_cancelling_records_payments_not_yet_moved(self, client, frozen_today):
        # 넘김 전(스케줄러 정지 등) 지나간 결제일은 해지 전에 낸 결제다.
        item = self._create(client, "2027-01-10")
        ExpiryItem.objects.filter(pk=item.pk).update(expiry_date=date(2026, 11, 10))
        client.patch(f"/api/v1/items/{item.id}/", {"is_cancelled": True}, format="json")
        item.refresh_from_db()
        assert _paid_dates(item) == [date(2026, 11, 10), date(2026, 12, 10)]
        assert item.expiry_date == date(2027, 1, 10)  # 서비스가 끝나는 날

    def test_reactivating_after_skipped_months_keeps_history_without_gap(
        self, client, frozen_today
    ):
        # 1~3월에 내고 3/20에 해지(다음 결제 4/8에서 멈춤), 12/14에 다시 켬.
        item = self._create(client, "2027-01-08")
        _paid(item, date(2026, 1, 8), date(2026, 2, 8), date(2026, 3, 8))
        ExpiryItem.objects.filter(pk=item.pk).update(
            expiry_date=date(2026, 4, 8), is_cancelled=True
        )
        client.patch(f"/api/v1/items/{item.id}/", {"is_cancelled": False}, format="json")
        item.refresh_from_db()
        assert item.expiry_date == date(2027, 1, 8)
        assert occurrences_between(item, date(2026, 1, 1), date(2027, 1, 1)) == [
            date(2026, 1, 8),
            date(2026, 2, 8),
            date(2026, 3, 8),
        ]
        advance_recurring_items(today=date(2027, 2, 9))
        assert occurrences_between(item, date(2026, 4, 1), date(2027, 3, 1)) == [
            date(2027, 1, 8),
            date(2027, 2, 8),
        ]


def _registered(item, on):
    """등록일(created_at)을 지정한다(지난 결제는 등록일이 아니라 입력한 결제일 기준)."""
    ExpiryItem.objects.filter(pk=item.pk).update(
        created_at=timezone.make_aware(datetime(on.year, on.month, on.day))
    )
    item.refresh_from_db()
    return item


@pytest.mark.django_db
@pytest.mark.usefixtures("frozen_today")
class TestOccurrencesBetween:
    def test_monthly_item_occurs_every_month(self, user):
        item = _registered(_make(user, date(2026, 12, 16)), date(2026, 12, 1))
        assert occurrences_between(item, date(2026, 12, 1), date(2027, 3, 1)) == [
            date(2026, 12, 16),
            date(2027, 1, 16),
            date(2027, 2, 16),
        ]

    def test_moved_item_keeps_this_months_past_payment(self, user):
        # 12/8에 결제하고 1/8로 넘어간 구독 — 12월에도 결제가 있었다.
        item = _make(user, date(2026, 12, 8))
        advance_recurring_items(today=date(2026, 12, 14))
        item.refresh_from_db()
        assert item.expiry_date == date(2027, 1, 8)
        assert occurrences_between(item, date(2026, 12, 1), date(2027, 1, 1)) == [date(2026, 12, 8)]

    def test_does_not_invent_payments_without_records(self, user):
        # "다음 결제 1/8"로 등록 — 12/8 결제는 이 서비스가 모르는 결제다.
        item = _make(user, date(2027, 1, 8))
        assert occurrences_between(item, date(2026, 12, 1), date(2027, 1, 1)) == []

    def test_no_made_up_payments_before_a_far_next_billing_date(self, user):
        # 무료 체험 구독, 첫 결제 3/8 — 12~2월엔 결제가 없다.
        item = _make(user, date(2027, 3, 8))
        assert occurrences_between(item, date(2026, 12, 1), date(2027, 4, 1)) == [date(2027, 3, 8)]

    def test_past_billing_date_before_moving_counts_as_paid(self, user):
        # 자정~00:05(넘기기 전): 지난 결제일 그대로 — 결제됨.
        item = _make(user, date(2026, 12, 8), amount=10000)
        [occurrence] = occurrences(item, date(2026, 12, 1), date(2027, 1, 1))
        assert (occurrence.on, occurrence.paid, occurrence.charged) == (
            date(2026, 12, 8),
            True,
            True,
        )

    def test_postponed_months_never_become_payments(self, user):
        # 12/8 결제 후 다음 결제를 1/8 → 3/8로 미룸. 3/8이 지나 넘어간 뒤에도 1·2월은 없다.
        item = _paid(_make(user, date(2027, 3, 8)), date(2026, 12, 8))
        advance_recurring_items(today=date(2027, 3, 9))
        assert occurrences_between(item, date(2026, 12, 1), date(2027, 4, 1)) == [
            date(2026, 12, 8),
            date(2027, 3, 8),
        ]

    def test_past_payment_keeps_its_amount(self, user):
        item = _paid(_make(user, date(2027, 1, 8), amount=17000), date(2026, 12, 8), amount=13500)
        [occurrence] = occurrences(item, date(2026, 12, 1), date(2027, 1, 1))
        assert occurrence.amount == 13500

    def test_cancelled_item_shows_end_date_without_charging_it(self, user):
        item = _paid(
            _make(user, date(2027, 1, 8), amount=55000, is_cancelled=True), date(2026, 12, 8)
        )
        found = occurrences(item, date(2026, 12, 1), date(2027, 3, 1))
        assert [(o.on, o.paid, o.charged) for o in found] == [
            (date(2026, 12, 8), True, True),
            (date(2027, 1, 8), False, False),
        ]
        [shown] = place_in_month([item], date(2026, 12, 1), date(2027, 1, 1))
        assert shown.is_paid is True

    def test_month_copies_show_recorded_amount_and_no_amount_for_end_date(self, user):
        paid = _paid(_make(user, date(2027, 1, 8), amount=17000), date(2026, 12, 8), amount=13500)
        ended = _make(user, date(2026, 12, 20), amount=55000, is_cancelled=True, title="보험")
        shown = place_in_month([paid, ended], date(2026, 12, 1), date(2027, 1, 1))
        assert [(i.title, i.amount) for i in shown] == [("넷플릭스", 13500), ("보험", None)]

    def test_one_time_and_ended_items_show_even_in_a_paid_month(self, user):
        # 12/3에 낸 뒤 1회성(12/20)으로 바꾼 항목, 12/3에 내고 12/20에 끝나는 해지 항목.
        one_time = _paid(_make(user, date(2026, 12, 20), cycle=ONE_TIME), date(2026, 12, 3))
        ended = _paid(
            _make(user, date(2026, 12, 20), is_cancelled=True, title="해지"), date(2026, 12, 3)
        )
        for item in (one_time, ended):
            assert occurrences_between(item, date(2026, 12, 1), date(2027, 1, 1)) == [
                date(2026, 12, 3),
                date(2026, 12, 20),
            ]

    def test_item_created_as_cancelled_still_shows_its_end_date(self, user):
        item = _make(user, date(2027, 3, 1), cycle=YEARLY, is_cancelled=True)
        assert occurrences_between(item, date(2027, 3, 1), date(2027, 4, 1)) == [date(2027, 3, 1)]

    def test_switching_one_time_to_monthly_does_not_backfill(self, user):
        item = _make(user, date(2027, 3, 8), cycle=ONE_TIME)
        ExpiryItem.objects.filter(pk=item.pk).update(billing_cycle=MONTHLY)
        item.refresh_from_db()
        assert occurrences_between(item, date(2026, 6, 1), date(2027, 3, 1)) == []

    def test_advancing_records_each_passed_payment(self, user):
        item = _make(user, date(2026, 10, 31), amount=9900)
        advance_recurring_items(today=date(2026, 12, 14))
        advance_recurring_items(today=date(2026, 12, 14))  # 다시 돌려도 중복 없음
        item.refresh_from_db()
        assert item.expiry_date == date(2026, 12, 31)
        assert list(item.payments.values_list("paid_on", "amount")) == [
            (date(2026, 10, 31), 9900),
            (date(2026, 11, 30), 9900),
        ]

    def test_far_month_is_computed_directly(self, user):
        # 먼 달도 그 달 근처 주기부터 계산한다(다음 결제일부터 한 달씩 걷지 않음).
        item = _registered(_make(user, date(2026, 12, 16)), date(2026, 12, 1))
        assert occurrences_between(item, date(2100, 11, 1), date(2100, 12, 1)) == [
            date(2100, 11, 16)
        ]
        assert occurrences_between(item, date(2000, 1, 1), date(2000, 2, 1)) == []

    def test_yearly_item_only_in_its_month(self, user):
        item = _registered(_make(user, date(2027, 3, 1), cycle=YEARLY), date(2026, 12, 1))
        assert occurrences_between(item, date(2026, 12, 1), date(2028, 6, 1)) == [
            date(2027, 3, 1),
            date(2028, 3, 1),
        ]

    def test_cancelled_and_one_time_items_occur_once(self, user):
        cancelled = _make(user, date(2026, 12, 16), is_cancelled=True)
        one_time = _make(user, date(2026, 12, 16), cycle=ONE_TIME)
        for item in (cancelled, one_time):
            assert occurrences_between(item, date(2026, 12, 1), date(2027, 6, 1)) == [
                date(2026, 12, 16)
            ]

    def test_month_end_clamp_in_expansion(self, user):
        item = _registered(_make(user, date(2027, 1, 31)), date(2027, 1, 1))
        assert occurrences_between(item, date(2027, 2, 1), date(2027, 4, 1)) == [
            date(2027, 2, 28),
            date(2027, 3, 31),
        ]


@pytest.mark.django_db
@pytest.mark.usefixtures("frozen_today")
class TestRecurringInStatsCalendarAndMonthFilter:
    TODAY = date(2026, 12, 14)

    @pytest.fixture
    def moved(self, user):
        # 매월 8일 55,000원 — 10/8로 등록, 12/8 결제 후 1/8로 넘어간 상태.
        item = _make(user, date(2027, 1, 8), amount=55000)
        return _paid(item, date(2026, 10, 8), date(2026, 11, 8), date(2026, 12, 8))

    def test_stats_keep_this_month_and_count_every_month(self, user, moved):
        months = get_item_stats(user, today=self.TODAY)["monthly_amounts"]
        assert [m["total_amount"] for m in months] == [55000] * 6

    def test_category_totals_use_the_same_six_months(self, user, moved):
        # 매월 55,000 × 6 + 매년 120,000(3월) — 해지한 구독·범위 밖 1회성은 빠진다.
        _make(user, date(2027, 3, 1), cycle=YEARLY, amount=120000, title="클라우드")
        _make(user, date(2027, 1, 20), amount=9000, is_cancelled=True, title="해지한 구독")
        _make(user, date(2028, 1, 1), cycle=ONE_TIME, amount=500000, title="먼 1회성")
        by_category = get_item_stats(user, today=self.TODAY)["by_category"]
        other = next(row for row in by_category if row["category"] == ExpiryItem.Category.OTHER)
        assert other["total_amount"] == 55000 * 6 + 120000

    def test_calendar_shows_past_payment_on_its_day(self, user, moved):
        days = get_monthly_calendar(user, year=2026, month=12)["days"]
        assert [(d["date"], [i.id for i in d["items"]]) for d in days] == [
            (date(2026, 12, 8), [moved.id])
        ]
        assert days[0]["items"][0].expiry_date == date(2026, 12, 8)
        moved.refresh_from_db()
        assert moved.expiry_date == date(2027, 1, 8)  # 사본만 바뀌고 저장되지 않음

    def test_calendar_shows_monthly_item_in_future_month(self, user, moved):
        days = get_monthly_calendar(user, year=2027, month=4)["days"]
        assert [d["date"] for d in days] == [date(2027, 4, 8)]

    def test_month_filter_includes_moved_item(self, user, moved):
        _make(user, date(2026, 12, 1), cycle=ONE_TIME, title="지난 1회성")
        _make(user, date(2027, 1, 20), cycle=ONE_TIME, title="다음 달 1회성")
        result = filter_items(ExpiryItem.objects.filter(user=user), month="2026-12")
        assert sorted(i.title for i in result) == ["넷플릭스", "지난 1회성"]


@pytest.fixture
def frozen_today(monkeypatch):
    """오늘을 2026-12-14로 고정한다(인자로 받은 시각을 바꾸는 호출은 그대로 둔다)."""
    real_localdate = timezone.localdate
    today = date(2026, 12, 14)

    def localdate(value=None, timezone=None):
        if value is None:
            return today
        return real_localdate(value, timezone)

    monkeypatch.setattr("django.utils.timezone.localdate", localdate)
    return today


@pytest.mark.django_db
class TestPaidAndMonthListApi:
    @pytest.fixture
    def client(self, user):
        api_client = APIClient()
        api_client.force_authenticate(user=user)
        return api_client

    @pytest.fixture
    def moved(self, user):
        # 10/8로 등록, 12/8 결제 후 1/8로 넘어간 매월 항목.
        item = _make(user, date(2027, 1, 8), amount=55000)
        return _paid(item, date(2026, 10, 8), date(2026, 11, 8), date(2026, 12, 8))

    def test_is_paid_only_for_past_recurring_payments(self, user, frozen_today):
        assert _make(user, date(2026, 12, 8)).is_paid is True
        assert _make(user, date(2026, 12, 8), cycle=ONE_TIME).is_paid is False
        assert _make(user, date(2026, 12, 8), is_cancelled=True).is_paid is False
        assert _make(user, date(2026, 12, 20)).is_paid is False

    def test_month_list_shows_payment_date_in_that_month(self, client, moved, frozen_today):
        response = client.get("/api/v1/items/?month=2026-12")

        assert response.status_code == 200
        [row] = response.data
        assert row["id"] == moved.id
        assert row["expiry_date"] == "2026-12-08"
        assert row["status"] == ExpiryItem.Status.EXPIRED
        assert row["is_paid"] is True
        assert row["days_until_expiry"] == -6

    def test_month_list_status_filter_uses_shown_date(self, client, moved, user, frozen_today):
        _make(user, date(2026, 12, 16), title="넷플릭스 16일")

        expired = client.get("/api/v1/items/?month=2026-12&status=expired").data
        urgent = client.get("/api/v1/items/?month=2026-12&status=urgent").data

        assert [row["id"] for row in expired] == [moved.id]
        assert [row["title"] for row in urgent] == ["넷플릭스 16일"]

    def test_list_without_month_keeps_next_billing_date(self, client, moved, frozen_today):
        [row] = client.get("/api/v1/items/").data
        assert row["expiry_date"] == "2027-01-08"
        assert row["is_paid"] is False


@pytest.mark.django_db
class TestOutOfRangeMonths:
    @pytest.fixture
    def client(self, user):
        api_client = APIClient()
        api_client.force_authenticate(user=user)
        return api_client

    def test_month_filter_outside_year_range_is_ignored(self, client, user):
        _make(user, date(2026, 12, 16))
        response = client.get("/api/v1/items/?month=9999-12")
        assert response.status_code == 200
        assert len(response.data) == 1  # 필터를 무시하고 전체 목록

    def test_calendar_rejects_year_outside_range(self, client):
        assert client.get("/api/v1/items/calendar/?year=9999&month=12").status_code == 400
        assert client.get("/api/v1/items/calendar/?year=2100&month=12").status_code == 200
