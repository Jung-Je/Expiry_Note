"""AllowAny 인증 엔드포인트(로그인, 비밀번호 재설정 등)의 IP 기준 rate limit 테스트.

`ScopedRateThrottle.THROTTLE_RATES`는 처음 import될 때 설정값을 복사해 굳어서, settings를
바꿔도 반영되지 않는다. 그래서 클래스 속성을 `monkeypatch`로 직접 덮어쓴다.
"""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


def _set_rate(monkeypatch: pytest.MonkeyPatch, scope: str, rate: str) -> None:
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {scope: rate})


@pytest.mark.django_db
def test_login_is_rate_limited_per_ip(monkeypatch):
    _set_rate(monkeypatch, "auth-login", "2/min")
    User.objects.create_user(
        email="brute@example.com", password="right-strong-pass-1", name="테스트"
    )
    client = APIClient()
    payload = {"email": "brute@example.com", "password": "wrong-password"}

    for _ in range(2):
        response = client.post("/api/v1/auth/login/", payload)
        assert response.status_code == 401

    throttled = client.post("/api/v1/auth/login/", payload)
    assert throttled.status_code == 429


@pytest.mark.django_db
def test_password_reset_request_is_rate_limited_per_ip(monkeypatch):
    _set_rate(monkeypatch, "auth-password-reset-request", "1/min")
    client = APIClient()

    first = client.post("/api/v1/auth/password/reset/", {"email": "nobody@example.com"})
    assert first.status_code == 200

    throttled = client.post("/api/v1/auth/password/reset/", {"email": "nobody@example.com"})
    assert throttled.status_code == 429


@pytest.mark.django_db
def test_signup_is_rate_limited_per_ip(monkeypatch):
    _set_rate(monkeypatch, "auth-signup", "1/min")
    client = APIClient()
    payload = {
        "email": "new-signup@example.com",
        "password": "a-strong-pass-1",
        "password_confirm": "a-strong-pass-1",
        "name": "테스트",
    }

    first = client.post("/api/v1/auth/signup/", payload)
    assert first.status_code == 201

    throttled = client.post(
        "/api/v1/auth/signup/", {**payload, "email": "another-signup@example.com"}
    )
    assert throttled.status_code == 429


@pytest.mark.django_db
def test_unthrottled_views_are_unaffected():
    # throttle_scope가 없는 뷰(예: me/)는 ScopedRateThrottle이 그냥 통과시킨다.
    user = User.objects.create_user(
        email="normal@example.com", password="a-strong-pass-1", name="테스트"
    )
    client = APIClient()
    client.force_authenticate(user=user)

    for _ in range(5):
        response = client.get("/api/v1/auth/me/")
        assert response.status_code == 200
