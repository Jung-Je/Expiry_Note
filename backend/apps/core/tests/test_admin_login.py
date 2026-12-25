from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import Client

from apps.accounts.models import User

LOGIN_URL = "/admin/login/"
PASSWORD = "a-strong-pass-1"


@pytest.fixture(autouse=True)
def _clear_failure_counts(settings):
    settings.ADMIN_LOGIN_FAILURE_LIMIT = 3
    settings.ADMIN_LOGIN_FAILURE_WINDOW_SECONDS = 15 * 60
    # admin 화면을 실제로 그린다. 테스트엔 collectstatic으로 만든 manifest가 없다.
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="admin@example.com", password=PASSWORD, name="관리자"
    )


def _login(username, password, ip="203.0.113.1"):
    return Client().post(
        LOGIN_URL,
        {"username": username, "password": password, "next": "/admin/"},
        HTTP_X_FORWARDED_FOR=ip,
    )


@pytest.mark.django_db
class TestAdminLoginFailureLimit:
    def test_correct_password_logs_in(self, staff):
        response = _login(staff.email, PASSWORD)

        assert response.status_code == 302

    def test_blocks_after_too_many_failures_even_with_the_right_password(self, staff):
        for _ in range(3):
            assert _login(staff.email, "wrong-password").status_code == 200

        response = _login(staff.email, PASSWORD)

        assert response.status_code == 429
        assert int(response["Retry-After"]) > 0
        assert "다시 시도해주세요" in response.content.decode()

    def test_blocks_one_ip_trying_many_accounts(self, staff):
        for index in range(3):
            _login(f"guess{index}@example.com", "wrong-password")

        assert _login(staff.email, PASSWORD).status_code == 429
        # 다른 IP는 막히지 않는다.
        assert _login(staff.email, PASSWORD, ip="198.51.100.7").status_code == 302

    def test_blocks_one_account_attacked_from_many_ips(self, staff):
        for index in range(3):
            _login(staff.email, "wrong-password", ip=f"198.51.100.{index}")

        assert _login(staff.email, PASSWORD, ip="192.0.2.50").status_code == 429

    def test_username_is_matched_case_insensitively(self, staff):
        for index in range(3):
            _login(staff.email.upper(), "wrong-password", ip=f"198.51.100.{index}")

        assert _login(staff.email, PASSWORD, ip="192.0.2.50").status_code == 429

    def test_unblocks_after_the_window(self, staff):
        with patch("apps.core.services.login_failures.time.time", return_value=1_000_000):
            for _ in range(3):
                _login(staff.email, "wrong-password")
        # 창(15분)이 지난 뒤.
        with patch(
            "apps.core.services.login_failures.time.time", return_value=1_000_000 + 15 * 60 + 1
        ):
            assert _login(staff.email, PASSWORD).status_code == 302

    def test_successful_login_resets_the_account_count(self, staff):
        for index in range(2):
            _login(staff.email, "wrong-password", ip=f"198.51.100.{index}")
        assert _login(staff.email, PASSWORD, ip="192.0.2.50").status_code == 302

        for index in range(2):
            _login(staff.email, "wrong-password", ip=f"198.51.100.{index + 10}")

        assert _login(staff.email, PASSWORD, ip="192.0.2.51").status_code == 302

    def test_login_page_itself_is_still_shown(self, staff):
        for _ in range(3):
            _login(staff.email, "wrong-password")

        response = Client().get(LOGIN_URL, HTTP_X_FORWARDED_FOR="203.0.113.1")

        assert response.status_code == 200
