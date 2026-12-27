from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.billing.models import Subscription
from apps.billing.services import PLAN_ITEM_LIMIT, PRO_ITEM_HARD_LIMIT
from apps.items.models import ExpiryItem
from apps.items.services import filter_items

FREE_PLAN_ITEM_LIMIT = PLAN_ITEM_LIMIT[Subscription.Plan.FREE]
BASIC_PLAN_ITEM_LIMIT = PLAN_ITEM_LIMIT[Subscription.Plan.BASIC]


def _make_item(user, *, title="test", days_from_today=0, **kwargs):
    return ExpiryItem.objects.create(
        user=user,
        title=title,
        expiry_date=timezone.localdate() + timedelta(days=days_from_today),
        **kwargs,
    )


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="owner@example.com", password="a-strong-pass-1", name="테스트"
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        email="other@example.com", password="a-strong-pass-1", name="다른유저"
    )


@pytest.fixture
def client(user):
    api_client = APIClient()
    api_client.force_authenticate(user=user)
    return api_client


class TestExpiryItemStatus:
    @pytest.mark.django_db
    def test_status_thresholds(self, user):
        assert _make_item(user, days_from_today=-1).status == ExpiryItem.Status.EXPIRED
        assert _make_item(user, days_from_today=0).status == ExpiryItem.Status.URGENT
        assert _make_item(user, days_from_today=7).status == ExpiryItem.Status.URGENT
        assert _make_item(user, days_from_today=8).status == ExpiryItem.Status.UPCOMING
        assert _make_item(user, days_from_today=30).status == ExpiryItem.Status.UPCOMING
        assert _make_item(user, days_from_today=31).status == ExpiryItem.Status.NORMAL


class TestFilterItems:
    @pytest.mark.django_db
    def test_filters_by_category(self, user):
        _make_item(user, title="넷플릭스", category=ExpiryItem.Category.SUBSCRIPTION)
        _make_item(user, title="자동차 보험", category=ExpiryItem.Category.INSURANCE)

        result = filter_items(ExpiryItem.objects.all(), category=ExpiryItem.Category.INSURANCE)

        assert [item.title for item in result] == ["자동차 보험"]

    @pytest.mark.django_db
    def test_filters_by_search(self, user):
        _make_item(user, title="넷플릭스 구독")
        _make_item(user, title="헬스장 멤버십")

        result = filter_items(ExpiryItem.objects.all(), search="넷플릭스")

        assert [item.title for item in result] == ["넷플릭스 구독"]

    @pytest.mark.django_db
    def test_filters_by_status(self, user):
        expired = _make_item(user, title="expired", days_from_today=-1)
        urgent = _make_item(user, title="urgent", days_from_today=3)
        upcoming = _make_item(user, title="upcoming", days_from_today=20)
        normal = _make_item(user, title="normal", days_from_today=100)

        assert list(filter_items(ExpiryItem.objects.all(), status="expired")) == [expired]
        assert list(filter_items(ExpiryItem.objects.all(), status="urgent")) == [urgent]
        assert list(filter_items(ExpiryItem.objects.all(), status="upcoming")) == [upcoming]
        assert list(filter_items(ExpiryItem.objects.all(), status="normal")) == [normal]


class TestExpiryItemAPI:
    @pytest.mark.django_db
    def test_create_item_assigns_current_user(self, client, user):
        response = client.post(
            "/api/v1/items/",
            {
                "title": "넷플릭스",
                "category": "subscription",
                "expiry_date": "2026-09-01",
                "amount": 17000,
            },
        )

        assert response.status_code == 201
        item = ExpiryItem.objects.get()
        assert item.user == user
        assert item.title == "넷플릭스"

    @pytest.mark.django_db
    def test_list_only_returns_own_items(self, client, user, other_user):
        _make_item(user, title="mine")
        _make_item(other_user, title="not mine")

        response = client.get("/api/v1/items/")

        assert response.status_code == 200
        assert [item["title"] for item in response.data] == ["mine"]

    @pytest.mark.django_db
    def test_cannot_retrieve_other_users_item(self, client, other_user):
        item = _make_item(other_user, title="not mine")

        response = client.get(f"/api/v1/items/{item.id}/")

        assert response.status_code == 404

    @pytest.mark.django_db
    def test_update_and_delete_own_item(self, client, user):
        item = _make_item(user, title="original")

        update_response = client.patch(f"/api/v1/items/{item.id}/", {"title": "renamed"})
        assert update_response.status_code == 200
        assert update_response.data["title"] == "renamed"

        delete_response = client.delete(f"/api/v1/items/{item.id}/")
        assert delete_response.status_code == 204
        assert not ExpiryItem.objects.filter(id=item.id).exists()

    @pytest.mark.django_db
    def test_requires_authentication(self):
        response = APIClient().get("/api/v1/items/")
        assert response.status_code == 401

    @pytest.mark.django_db
    def test_create_item_with_contract_fields(self, client):
        response = client.post(
            "/api/v1/items/",
            {
                "title": "넷플릭스",
                "category": "subscription",
                "expiry_date": "2026-09-01",
                "amount": 17000,
                "billing_cycle": "monthly",
                "contract_end_date": "2027-09-01",
                "cancel_url": "https://www.netflix.com/cancelplan",
            },
        )

        assert response.status_code == 201
        item = ExpiryItem.objects.get()
        assert item.billing_cycle == ExpiryItem.BillingCycle.MONTHLY
        assert item.contract_end_date.isoformat() == "2027-09-01"
        assert item.cancel_url == "https://www.netflix.com/cancelplan"
        assert item.is_cancelled is False

    @pytest.mark.django_db
    def test_contract_fields_default_when_omitted(self, client, user):
        item = _make_item(user)

        assert item.billing_cycle == ExpiryItem.BillingCycle.ONE_TIME
        assert item.contract_end_date is None
        assert item.cancel_url == ""
        assert item.is_cancelled is False

    @pytest.mark.django_db
    def test_mark_item_cancelled(self, client, user):
        item = _make_item(user)

        response = client.patch(f"/api/v1/items/{item.id}/", {"is_cancelled": True})

        assert response.status_code == 200
        item.refresh_from_db()
        assert item.is_cancelled is True


class TestExpiryItemValidation:
    @pytest.mark.django_db
    @pytest.mark.parametrize("field", ["expiry_date", "contract_end_date"])
    @pytest.mark.parametrize("value", ["0202-10-12", "1999-12-31", "2101-01-01"])
    def test_rejects_dates_outside_reasonable_years(self, client, field, value):
        payload = {"title": "넷플릭스", "expiry_date": "2026-11-01", field: value}

        response = client.post("/api/v1/items/", payload, format="json")

        assert response.status_code == 400
        assert field in response.data
        assert not ExpiryItem.objects.exists()

    @pytest.mark.django_db
    def test_rejects_notify_days_before_over_a_year(self, client):
        response = client.post(
            "/api/v1/items/",
            {"title": "넷플릭스", "expiry_date": "2026-11-01", "notify_days_before": 366},
            format="json",
        )

        assert response.status_code == 400
        assert "notify_days_before" in response.data

    @pytest.mark.django_db
    @pytest.mark.parametrize("amount", [-1, 12.5])
    def test_rejects_amount_that_is_not_a_non_negative_integer(self, client, amount):
        response = client.post(
            "/api/v1/items/",
            {"title": "넷플릭스", "expiry_date": "2026-11-01", "amount": amount},
            format="json",
        )

        assert response.status_code == 400
        assert "amount" in response.data

    @pytest.mark.django_db
    def test_allows_contract_end_date_before_expiry_date(self, client):
        # 약정은 이미 끝났고 월 결제만 이어지는 구독 — 정상적인 입력이다.
        response = client.post(
            "/api/v1/items/",
            {
                "title": "인터넷",
                "expiry_date": "2026-11-01",
                "contract_end_date": "2026-01-31",
                "billing_cycle": "monthly",
            },
            format="json",
        )

        assert response.status_code == 201


class TestFreePlanItemLimit:
    @pytest.mark.django_db
    def test_free_plan_blocks_creation_past_limit(self, client, user):
        for i in range(FREE_PLAN_ITEM_LIMIT):
            _make_item(user, title=f"item-{i}")

        response = client.post(
            "/api/v1/items/",
            {"title": "one too many", "category": "subscription", "expiry_date": "2026-09-01"},
        )

        assert response.status_code == 400
        assert ExpiryItem.objects.filter(user=user).count() == FREE_PLAN_ITEM_LIMIT
        assert "베이직" in response.data[0]

    @pytest.mark.django_db
    def test_basic_plan_blocks_creation_past_its_limit(self, client, user):
        Subscription.objects.create(user=user, plan=Subscription.Plan.BASIC)
        for i in range(BASIC_PLAN_ITEM_LIMIT):
            _make_item(user, title=f"item-{i}")

        response = client.post(
            "/api/v1/items/",
            {"title": "one too many", "category": "subscription", "expiry_date": "2026-09-01"},
        )

        assert response.status_code == 400
        assert "프로" in response.data[0]

    @pytest.mark.django_db
    def test_free_plan_allows_creation_under_limit(self, client, user):
        for i in range(FREE_PLAN_ITEM_LIMIT - 1):
            _make_item(user, title=f"item-{i}")

        response = client.post(
            "/api/v1/items/",
            {"title": "last one", "category": "subscription", "expiry_date": "2026-09-01"},
        )

        assert response.status_code == 201

    @pytest.mark.django_db
    def test_pro_plan_has_no_limit(self, client, user):
        Subscription.objects.create(user=user, plan=Subscription.Plan.PRO)
        for i in range(FREE_PLAN_ITEM_LIMIT):
            _make_item(user, title=f"item-{i}")

        response = client.post(
            "/api/v1/items/",
            {"title": "beyond free limit", "category": "subscription", "expiry_date": "2026-09-01"},
        )

        assert response.status_code == 201

    @pytest.mark.django_db
    def test_pro_plan_stops_at_the_abuse_ceiling(self, client, user):
        Subscription.objects.create(user=user, plan=Subscription.Plan.PRO)
        ExpiryItem.objects.bulk_create(
            ExpiryItem(user=user, title=f"item-{i}", expiry_date="2026-09-01")
            for i in range(PRO_ITEM_HARD_LIMIT)
        )

        response = client.post(
            "/api/v1/items/",
            {"title": "one too many", "category": "subscription", "expiry_date": "2026-09-01"},
        )

        assert response.status_code == 400
        assert ExpiryItem.objects.filter(user=user).count() == PRO_ITEM_HARD_LIMIT

    @pytest.mark.django_db
    def test_rejects_a_memo_over_2000_characters(self, client):
        response = client.post(
            "/api/v1/items/",
            {"title": "넷플릭스", "expiry_date": "2026-09-01", "memo": "가" * 2001},
        )

        assert response.status_code == 400
        assert "memo" in response.data
