import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.core.exceptions import throttled_message


@pytest.mark.parametrize(
    ("wait", "expected"),
    [
        (None, "요청이 너무 많아요. 잠시 후 다시 시도해주세요."),
        (0.2, "요청이 너무 많아요. 1초 뒤에 다시 시도해주세요."),
        (59, "요청이 너무 많아요. 59초 뒤에 다시 시도해주세요."),
        (60, "요청이 너무 많아요. 약 1분 뒤에 다시 시도해주세요."),
        (61, "요청이 너무 많아요. 약 2분 뒤에 다시 시도해주세요."),
        (3599, "요청이 너무 많아요. 약 1시간 뒤에 다시 시도해주세요."),
        (3601, "요청이 너무 많아요. 약 2시간 뒤에 다시 시도해주세요."),
    ],
)
def test_throttled_message_rounds_up_to_a_readable_unit(wait, expected):
    assert throttled_message(wait) == expected


@pytest.mark.django_db
def test_throttled_response_uses_the_readable_message(monkeypatch):
    cache.clear()
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {"auth-password-reset-request": "1/hour"}
    )
    client = APIClient()
    payload = {"email": "nobody@example.com"}

    client.post("/api/v1/auth/password/reset/", payload)
    throttled = client.post("/api/v1/auth/password/reset/", payload)

    assert throttled.status_code == 429
    assert throttled.data["detail"].startswith("요청이 너무 많아요.")
    assert "Retry-After" in throttled
    cache.clear()


@pytest.mark.django_db
def test_other_errors_keep_the_default_response():
    response = APIClient().get("/api/v1/auth/me/")

    assert response.status_code == 401
    assert "요청이 너무 많아요" not in str(response.data)
