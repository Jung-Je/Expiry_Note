import pytest
from django.conf import settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.accounts.services import InvalidCurrentPassword, change_password, withdraw


@pytest.fixture
def password():
    return "old-strong-pass-1"


@pytest.fixture
def user(db, password):
    return User.objects.create_user(email="owner@example.com", password=password, name="원래이름")


@pytest.fixture
def client(user):
    api_client = APIClient()
    api_client.force_authenticate(user=user)
    return api_client


class TestChangePasswordService:
    @pytest.mark.django_db
    def test_changes_password_when_current_password_is_correct(self, user):
        change_password(
            user, current_password="old-strong-pass-1", new_password="new-strong-pass-1"
        )

        user.refresh_from_db()
        assert user.check_password("new-strong-pass-1")

    @pytest.mark.django_db
    def test_rejects_wrong_current_password(self, user):
        with pytest.raises(InvalidCurrentPassword):
            change_password(
                user, current_password="wrong-password", new_password="new-strong-pass-1"
            )

        user.refresh_from_db()
        assert user.check_password("old-strong-pass-1")


class TestWithdrawService:
    @pytest.mark.django_db
    def test_deletes_the_user(self, user):
        user_id = user.id

        withdraw(user)

        assert not User.objects.filter(id=user_id).exists()


class TestMeAPI:
    @pytest.mark.django_db
    def test_updates_name(self, client, user):
        response = client.patch("/api/v1/auth/me/", {"name": "새이름"})

        assert response.status_code == 200
        assert response.data["name"] == "새이름"
        user.refresh_from_db()
        assert user.name == "새이름"

    @pytest.mark.django_db
    def test_email_is_not_editable_via_profile_update(self, client, user):
        response = client.patch("/api/v1/auth/me/", {"email": "new@example.com"})

        assert response.status_code == 200
        user.refresh_from_db()
        assert user.email == "owner@example.com"

    @pytest.mark.django_db
    def test_delete_withdraws_account_with_the_current_password(self, client, user, password):
        response = client.delete("/api/v1/auth/me/", {"password": password}, format="json")

        assert response.status_code == 204
        assert not User.objects.filter(id=user.id).exists()

    @pytest.mark.django_db
    @pytest.mark.parametrize("body", [{}, {"password": "wrong-pass-1"}])
    def test_delete_keeps_the_account_without_the_right_password(self, client, user, body):
        response = client.delete("/api/v1/auth/me/", body, format="json")

        assert response.status_code == 400
        assert User.objects.filter(id=user.id).exists()

    @pytest.mark.django_db
    def test_delete_needs_no_password_for_a_kakao_only_account(self, client, user):
        user.set_unusable_password()
        user.save()

        response = client.delete("/api/v1/auth/me/")

        assert response.status_code == 204
        assert not User.objects.filter(id=user.id).exists()

    @pytest.mark.django_db
    def test_requires_authentication(self):
        response = APIClient().get("/api/v1/auth/me/")
        assert response.status_code == 401


class TestChangePasswordAPI:
    @pytest.mark.django_db
    def test_changes_password(self, client, user):
        response = client.post(
            "/api/v1/auth/password/change/",
            {"current_password": "old-strong-pass-1", "new_password": "new-strong-pass-1"},
        )

        assert response.status_code == 200
        user.refresh_from_db()
        assert user.check_password("new-strong-pass-1")

    @pytest.mark.django_db
    def test_keeps_this_device_signed_in_and_signs_out_others(self, client, user):
        other_device = RefreshToken.for_user(user)
        client.cookies[settings.JWT_REFRESH_COOKIE_NAME] = str(RefreshToken.for_user(user))

        client.post(
            "/api/v1/auth/password/change/",
            {"current_password": "old-strong-pass-1", "new_password": "new-strong-pass-1"},
        )

        this_device = APIClient()
        this_device.cookies[settings.JWT_REFRESH_COOKIE_NAME] = client.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ].value
        assert this_device.post("/api/v1/auth/token/refresh/").status_code == 200

        other = APIClient()
        other.cookies[settings.JWT_REFRESH_COOKIE_NAME] = str(other_device)
        assert other.post("/api/v1/auth/token/refresh/").status_code == 401

    @pytest.mark.django_db
    def test_rejects_wrong_current_password(self, client, user):
        response = client.post(
            "/api/v1/auth/password/change/",
            {"current_password": "wrong", "new_password": "new-strong-pass-1"},
        )

        assert response.status_code == 400
        user.refresh_from_db()
        assert user.check_password("old-strong-pass-1")

    @pytest.mark.django_db
    def test_rejects_weak_new_password(self, client):
        response = client.post(
            "/api/v1/auth/password/change/",
            {"current_password": "old-strong-pass-1", "new_password": "123"},
        )

        assert response.status_code == 400


class TestLogoutAPI:
    @pytest.mark.django_db
    def test_blacklists_refresh_token(self, client, user):
        refresh = RefreshToken.for_user(user)

        response = client.post("/api/v1/auth/logout/", {"refresh": str(refresh)})

        assert response.status_code == 204
        refresh_response = APIClient().post(
            "/api/v1/auth/token/refresh/", {"refresh": str(refresh)}
        )
        assert refresh_response.status_code == 401

    @pytest.mark.django_db
    def test_rejects_invalid_token(self, client):
        response = client.post("/api/v1/auth/logout/", {"refresh": "not-a-real-token"})

        assert response.status_code == 400

    @pytest.mark.django_db
    def test_requires_authentication(self):
        response = APIClient().post("/api/v1/auth/logout/", {"refresh": "whatever"})
        assert response.status_code == 401
