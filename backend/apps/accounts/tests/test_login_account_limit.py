"""이메일 로그인 API의 계정별 실패 제한. IP별 시도 제한은 test_throttling.py."""

from unittest.mock import patch

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User
from apps.core.services.login_failures import account_key, record_failure

LOGIN_URL = "/api/v1/auth/login/"
PASSWORD = "right-strong-pass-1"


@pytest.fixture(autouse=True)
def _setup(settings, monkeypatch):
    settings.LOGIN_ACCOUNT_FAILURE_LIMIT = 3
    settings.LOGIN_ACCOUNT_FAILURE_WINDOW_SECONDS = 15 * 60
    # IP별 제한은 이 테스트의 관심사가 아니라 넉넉히 푼다.
    monkeypatch.setattr(
        ScopedRateThrottle,
        "THROTTLE_RATES",
        {"auth-login": "1000/min", "auth-password-reset-confirm": "1000/min"},
    )
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="owner@example.com", password=PASSWORD, name="테스트")


def _login(email, password, ip="203.0.113.1"):
    return APIClient().post(
        LOGIN_URL, {"email": email, "password": password}, HTTP_X_FORWARDED_FOR=ip
    )


@pytest.mark.django_db
class TestLoginAccountFailureLimit:
    def test_blocks_an_account_attacked_from_many_ips(self, user):
        for index in range(3):
            assert _login(user.email, "wrong-password", ip=f"198.51.100.{index}").status_code == 401

        response = _login(user.email, PASSWORD, ip="192.0.2.50")

        assert response.status_code == 429
        assert int(response["Retry-After"]) > 0
        assert "다시 시도해주세요" in response.data["detail"]

    def test_email_is_matched_case_insensitively(self, user):
        for _ in range(3):
            _login("OWNER@example.com", "wrong-password")

        assert _login(user.email, PASSWORD).status_code == 429

    def test_other_accounts_are_not_affected(self, user):
        User.objects.create_user(email="other@example.com", password=PASSWORD, name="다른 사람")
        for _ in range(3):
            _login(user.email, "wrong-password")

        assert _login("other@example.com", PASSWORD).status_code == 200

    def test_successful_login_resets_the_count(self, user):
        for _ in range(2):
            _login(user.email, "wrong-password")
        assert _login(user.email, PASSWORD).status_code == 200

        for _ in range(2):
            _login(user.email, "wrong-password")

        assert _login(user.email, PASSWORD).status_code == 200

    def test_unblocks_after_the_window(self, user):
        with patch("apps.core.services.login_failures.time.time", return_value=1_000_000):
            for _ in range(3):
                _login(user.email, "wrong-password")
        with patch(
            "apps.core.services.login_failures.time.time", return_value=1_000_000 + 15 * 60 + 1
        ):
            assert _login(user.email, PASSWORD).status_code == 200

    def test_password_reset_unblocks_the_owner(self, user):
        for _ in range(3):
            _login(user.email, "wrong-password")

        response = APIClient().post(
            "/api/v1/auth/password/reset/confirm/",
            {
                "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                "token": default_token_generator.make_token(user),
                "new_password": "brand-new-pass-2",
            },
        )
        assert response.status_code == 200

        assert _login(user.email, "brand-new-pass-2").status_code == 200

    def test_admin_login_failures_do_not_block_api_login(self, user):
        # admin과 API는 따로 센다.
        admin_key = account_key("admin", user.email)
        for _ in range(5):
            record_failure([admin_key], window_seconds=15 * 60)

        assert _login(user.email, PASSWORD).status_code == 200
