from smtplib import SMTPException
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User
from apps.accounts.models.user import PLACEHOLDER_EMAIL_DOMAIN
from apps.accounts.services import verify_email

RESEND_URL = "/api/v1/auth/email/verify/resend/"


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    # 재발송은 시간당 횟수 제한이 있어서 다른 테스트의 기록이 남으면 429가 난다.
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def unverified_user(db):
    return User.objects.create_user(
        email="unverified@example.com", password="a-strong-pass-1", name="미인증"
    )


def _placeholder_kakao_user(kakao_id: str) -> User:
    """카카오에서 이메일을 받지 못해 가짜 주소로 가입한 회원(services/kakao.py와 같은 모양)."""
    return User.objects.create_user(
        email=f"kakao_{kakao_id}@{PLACEHOLDER_EMAIL_DOMAIN}",
        name="카카오 사용자",
        kakao_id=kakao_id,
        signup_source=User.SignupSource.KAKAO,
    )


def _client_for(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _link_params(body: str) -> dict[str, str]:
    link = next(line for line in body.splitlines() if "/verify-email?" in line)
    return {key: values[0] for key, values in parse_qs(urlparse(link).query).items()}


@pytest.mark.django_db
def test_resend_sends_a_link_that_verifies_the_email(unverified_user):
    response = _client_for(unverified_user).post(RESEND_URL)

    assert response.status_code == 204
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [unverified_user.email]

    verify_email(**_link_params(mail.outbox[0].body))
    unverified_user.refresh_from_db()
    assert unverified_user.is_email_verified is True


@pytest.mark.django_db
def test_already_verified_user_is_rejected(unverified_user):
    unverified_user.is_email_verified = True
    unverified_user.save()

    response = _client_for(unverified_user).post(RESEND_URL)

    assert response.status_code == 400
    assert mail.outbox == []


@pytest.mark.django_db
def test_kakao_placeholder_address_is_rejected():
    # 카카오에서 이메일을 받지 못하면 메일이 가지 않는 가짜 주소로 가입된다.
    kakao_user = _placeholder_kakao_user("4242")
    assert kakao_user.has_real_email is False

    response = _client_for(kakao_user).post(RESEND_URL)

    assert response.status_code == 400
    assert mail.outbox == []


@pytest.mark.django_db
def test_requires_authentication():
    response = APIClient().post(RESEND_URL)

    assert response.status_code == 401


@pytest.mark.django_db
def test_mail_failure_is_reported(unverified_user):
    with patch("apps.accounts.services.email.send_mail", side_effect=SMTPException("down")):
        response = _client_for(unverified_user).post(RESEND_URL)

    assert response.status_code == 503


@pytest.mark.django_db
def test_resend_is_rate_limited(monkeypatch, unverified_user):
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {"auth-email-verify-resend": "1/hour"}
    )
    client = _client_for(unverified_user)

    assert client.post(RESEND_URL).status_code == 204
    assert client.post(RESEND_URL).status_code == 429
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_me_tells_whether_the_address_can_receive_mail(unverified_user):
    kakao_user = _placeholder_kakao_user("4343")

    assert _client_for(unverified_user).get("/api/v1/auth/me/").data["can_receive_email"] is True
    assert _client_for(kakao_user).get("/api/v1/auth/me/").data["can_receive_email"] is False


@pytest.mark.django_db
def test_admin_cannot_verify_a_placeholder_address():
    staff = User.objects.create_user(
        email="staff@example.com", password="a-strong-pass-1", name="관리자", is_staff=True
    )
    kakao_user = _placeholder_kakao_user("4444")

    response = _client_for(staff).post(f"/api/v1/auth/admin/users/{kakao_user.id}/verify-email/")

    assert response.status_code == 400
    kakao_user.refresh_from_db()
    assert kakao_user.is_email_verified is False
