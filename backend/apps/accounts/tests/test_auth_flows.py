from unittest.mock import patch

import pytest
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.accounts.services import (
    InvalidKakaoCode,
    InvalidKakaoToken,
    InvalidVerificationToken,
    UnverifiedEmailAccountExists,
    change_password,
    confirm_password_reset,
    exchange_kakao_code,
    get_or_create_kakao_user,
    request_password_reset,
    signup,
    verify_email,
    withdraw,
)
from apps.accounts.services.tokens import email_verification_token_generator


@pytest.mark.django_db
def test_signup_creates_unverified_user_and_sends_email():
    user = signup(email="new@example.com", password="a-strong-pass-1", name="테스트")

    assert User.objects.filter(email="new@example.com").exists()
    assert user.check_password("a-strong-pass-1")
    assert user.is_email_verified is False
    assert len(mail.outbox) == 1
    assert "인증" in mail.outbox[0].subject


@pytest.mark.django_db
def test_verify_email_marks_user_verified():
    user = signup(email="verify@example.com", password="a-strong-pass-1", name="테스트")
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token_generator.make_token(user)

    verified_user = verify_email(uid=uid, token=token)

    user.refresh_from_db()
    assert user.is_email_verified is True
    assert verified_user.pk == user.pk


@pytest.mark.django_db
def test_verify_email_rejects_bad_token():
    user = signup(email="badtoken@example.com", password="a-strong-pass-1", name="테스트")
    uid = urlsafe_base64_encode(force_bytes(user.pk))

    with pytest.raises(InvalidVerificationToken):
        verify_email(uid=uid, token="not-a-real-token")


@pytest.mark.django_db
def test_password_reset_round_trip():
    user = User.objects.create_user(email="reset@example.com", password="old-pass-1", name="테스트")
    mail.outbox = []

    request_password_reset(email=user.email)
    assert len(mail.outbox) == 1

    body = mail.outbox[0].body
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = body.split("token=")[1].strip()

    confirm_password_reset(uid=uid, token=token, new_password="new-strong-pass-1")

    user.refresh_from_db()
    assert user.check_password("new-strong-pass-1")


@pytest.mark.django_db
def test_password_reset_request_is_silent_for_unknown_email():
    request_password_reset(email="nobody@example.com")
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_password_reset_confirm_revokes_existing_refresh_tokens():
    user = User.objects.create_user(
        email="revoke-reset@example.com", password="old-pass-1", name="테스트"
    )
    RefreshToken.for_user(user)
    RefreshToken.for_user(user)
    assert OutstandingToken.objects.filter(user=user).count() == 2
    assert BlacklistedToken.objects.filter(token__user=user).count() == 0

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    mail.outbox = []
    request_password_reset(email=user.email)
    token = mail.outbox[0].body.split("token=")[1].strip()

    confirm_password_reset(uid=uid, token=token, new_password="new-strong-pass-1")

    assert BlacklistedToken.objects.filter(token__user=user).count() == 2


@pytest.mark.django_db
def test_change_password_revokes_existing_refresh_tokens():
    user = User.objects.create_user(
        email="revoke-change@example.com", password="old-pass-1", name="테스트"
    )
    RefreshToken.for_user(user)
    assert BlacklistedToken.objects.filter(token__user=user).count() == 0

    change_password(user, current_password="old-pass-1", new_password="new-strong-pass-1")

    assert BlacklistedToken.objects.filter(token__user=user).count() == 1


@pytest.mark.django_db
def test_withdraw_revokes_existing_refresh_tokens_before_deleting_user():
    user = User.objects.create_user(
        email="revoke-withdraw@example.com", password="old-pass-1", name="테스트"
    )
    RefreshToken.for_user(user)
    outstanding_id = OutstandingToken.objects.get(user=user).id

    withdraw(user)

    assert not User.objects.filter(email="revoke-withdraw@example.com").exists()
    assert BlacklistedToken.objects.filter(token_id=outstanding_id).exists()


@pytest.mark.django_db
def test_kakao_login_creates_user_from_profile():
    fake_response = {
        "id": 123456789,
        "kakao_account": {
            "email": "kakao-user@example.com",
            "is_email_valid": True,
            "is_email_verified": True,
            "profile": {"nickname": "카카오유저"},
        },
    }
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = fake_response

        user = get_or_create_kakao_user("fake-kakao-access-token")

    assert user.kakao_id == "123456789"
    assert user.email == "kakao-user@example.com"
    assert user.name == "카카오유저"
    assert user.signup_source == User.SignupSource.KAKAO
    assert user.has_usable_password() is False

    # 같은 카카오 계정으로 다시 로그인하면 새 유저를 만들지 않고 그대로 반환한다.
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = fake_response

        same_user = get_or_create_kakao_user("fake-kakao-access-token")

    assert same_user.pk == user.pk
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_kakao_login_rejects_invalid_token():
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 401
        mock_get.return_value.text = "invalid token"

        with pytest.raises(InvalidKakaoToken):
            get_or_create_kakao_user("bad-token")


@pytest.mark.django_db
def test_kakao_login_falls_back_to_properties_nickname():
    # 프로필 동의가 없으면 properties.nickname을 쓴다.
    fake_response = {
        "id": 999,
        "kakao_account": {
            "email": "no-profile-consent@example.com",
            "is_email_valid": True,
            "is_email_verified": True,
        },
        "properties": {"nickname": "레거시닉네임"},
    }
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = fake_response

        user = get_or_create_kakao_user("fake-token")

    assert user.name == "레거시닉네임"


@pytest.mark.django_db
def test_kakao_login_heals_placeholder_name_on_next_login():
    # 예전엔 닉네임을 못 읽어와서 "카카오 사용자"로 저장됐던 유저가, 다음
    # 로그인에서 진짜 닉네임을 받아오면 자동으로 고쳐진다.
    user = User.objects.create(
        email="ghost-name@example.com",
        name="카카오 사용자",
        kakao_id="555",
        signup_source=User.SignupSource.KAKAO,
    )
    fake_response = {
        "id": 555,
        "kakao_account": {"profile": {"nickname": "진짜이름"}},
    }
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = fake_response

        get_or_create_kakao_user("fake-token")

    user.refresh_from_db()
    assert user.name == "진짜이름"


@pytest.mark.django_db
def test_kakao_login_does_not_overwrite_a_real_existing_name():
    user = User.objects.create(
        email="already-named@example.com",
        name="유저가 직접 지은 이름",
        kakao_id="777",
        signup_source=User.SignupSource.KAKAO,
    )
    fake_response = {
        "id": 777,
        "kakao_account": {"profile": {"nickname": "카카오에서 온 닉네임"}},
    }
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = fake_response

        get_or_create_kakao_user("fake-token")

    user.refresh_from_db()
    assert user.name == "유저가 직접 지은 이름"


def test_exchange_kakao_code_returns_access_token(settings):
    settings.KAKAO_REST_API_KEY = "rest-api-key"
    settings.KAKAO_CLIENT_SECRET = ""

    with patch("apps.accounts.services.kakao.requests.post") as mock_post:
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {"access_token": "issued-access-token"}

        token = exchange_kakao_code(
            code="auth-code", redirect_uri="http://localhost:5173/auth/kakao/callback"
        )

    assert token == "issued-access-token"
    _, kwargs = mock_post.call_args
    assert kwargs["data"]["client_id"] == "rest-api-key"
    assert kwargs["data"]["redirect_uri"] == "http://localhost:5173/auth/kakao/callback"
    assert kwargs["data"]["code"] == "auth-code"
    # client_secret이 설정 안 돼있으면(카카오 앱에서 꺼둔 경우) 아예 안 보낸다.
    assert "client_secret" not in kwargs["data"]


def test_exchange_kakao_code_includes_client_secret_when_configured(settings):
    settings.KAKAO_REST_API_KEY = "rest-api-key"
    settings.KAKAO_CLIENT_SECRET = "shh-its-a-secret"

    with patch("apps.accounts.services.kakao.requests.post") as mock_post:
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {"access_token": "issued-access-token"}

        exchange_kakao_code(code="auth-code", redirect_uri="http://localhost:5173/x")

    _, kwargs = mock_post.call_args
    assert kwargs["data"]["client_secret"] == "shh-its-a-secret"


def test_exchange_kakao_code_rejects_invalid_code():
    with patch("apps.accounts.services.kakao.requests.post") as mock_post:
        mock_post.return_value.status_code = 400
        mock_post.return_value.text = "invalid_grant"

        with pytest.raises(InvalidKakaoCode):
            exchange_kakao_code(code="bad-code", redirect_uri="http://localhost:5173/x")


@pytest.mark.django_db
def test_exchange_kakao_code_rejects_a_200_without_access_token():
    with patch("apps.accounts.services.kakao.requests.post") as mock_post:
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {"error": "something"}

        with pytest.raises(InvalidKakaoCode):
            exchange_kakao_code(code="code", redirect_uri="http://localhost:5173/x")


@pytest.mark.django_db
@pytest.mark.parametrize("body", [{}, {"id": None}, ["not", "a", "dict"]])
def test_kakao_login_rejects_a_profile_without_id(body):
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = body

        with pytest.raises(InvalidKakaoToken):
            get_or_create_kakao_user("token")


def _kakao_user_from(profile: dict) -> User:
    with patch("apps.accounts.services.kakao.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = profile
        return get_or_create_kakao_user("fake-kakao-access-token")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "flags",
    [
        {"is_email_valid": True, "is_email_verified": False},
        {"is_email_valid": False, "is_email_verified": True},
        {},
    ],
)
def test_kakao_login_does_not_link_an_unverified_email_to_an_existing_account(flags):
    # 카카오계정에 남의 이메일을 인증 없이 적어 두고 로그인해도 그 사람 계정에 연결되면 안 된다.
    victim = User.objects.create_user(
        email="victim@example.com", password="a-strong-pass-1", name="피해자"
    )

    user = _kakao_user_from({"id": 555, "kakao_account": {"email": victim.email, **flags}})

    assert user.pk != victim.pk
    victim.refresh_from_db()
    assert victim.kakao_id is None
    # 믿을 수 없는 이메일은 쓰지 않고 가짜 주소로 새로 가입시킨다.
    assert user.email == "kakao_555@users.noreply.expirynote"
    assert user.is_email_verified is False


@pytest.mark.django_db
def test_kakao_login_links_a_verified_email_to_an_existing_account():
    owner = User.objects.create_user(
        email="owner@example.com", password="a-strong-pass-1", name="주인", is_email_verified=True
    )

    user = _kakao_user_from(
        {
            "id": 556,
            "kakao_account": {
                "email": owner.email,
                "is_email_valid": True,
                "is_email_verified": True,
            },
        }
    )

    assert user.pk == owner.pk
    owner.refresh_from_db()
    assert owner.kakao_id == "556"


@pytest.mark.django_db
def test_email_signup_rejects_the_kakao_placeholder_domain():
    response = APIClient().post(
        "/api/v1/auth/signup/",
        {
            "email": "kakao_4242@users.noreply.expirynote",
            "password": "a-strong-pass-1",
            "password_confirm": "a-strong-pass-1",
            "name": "가로채기",
        },
    )

    assert response.status_code == 400
    assert "email" in response.data
    assert not User.objects.filter(email__iexact="kakao_4242@users.noreply.expirynote").exists()


@pytest.mark.django_db
def test_kakao_login_does_not_link_to_an_unverified_email_account():
    # 공격자가 피해자 이메일로 먼저 가입해 두고 인증은 안 한 상황. 피해자가 카카오로 로그인해도
    # 그 계정에 연결되면 안 된다(연결되면 공격자가 비밀번호로 같은 계정에 들어온다).
    squatted = User.objects.create_user(
        email="victim@example.com", password="attacker-pass-1", name="선점"
    )
    profile = {
        "id": 557,
        "kakao_account": {
            "email": squatted.email,
            "is_email_valid": True,
            "is_email_verified": True,
        },
    }

    with pytest.raises(UnverifiedEmailAccountExists):
        _kakao_user_from(profile)

    squatted.refresh_from_db()
    assert squatted.kakao_id is None
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_kakao_login_view_explains_an_unverified_email_account():
    User.objects.create_user(email="victim@example.com", password="attacker-pass-1", name="선점")
    profile = {
        "id": 558,
        "kakao_account": {
            "email": "victim@example.com",
            "is_email_valid": True,
            "is_email_verified": True,
        },
    }
    with (
        patch("apps.accounts.services.kakao.requests.post") as mock_post,
        patch("apps.accounts.services.kakao.requests.get") as mock_get,
    ):
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {"access_token": "fake-kakao-access-token"}
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = profile
        response = APIClient().post(
            "/api/v1/auth/kakao/login/",
            {"code": "fake-code", "redirect_uri": "http://localhost:5173/auth/kakao/callback"},
        )

    assert response.status_code == 409
    assert "비밀번호 재설정" in response.data["detail"]
    assert "access" not in response.data


@pytest.mark.django_db
def test_kakao_login_replaces_the_placeholder_once_kakao_verifies_the_email():
    first = _kakao_user_from(
        {"id": 559, "kakao_account": {"email": "later@example.com", "is_email_verified": False}}
    )
    assert first.has_real_email is False

    again = _kakao_user_from(
        {
            "id": 559,
            "kakao_account": {
                "email": "later@example.com",
                "is_email_valid": True,
                "is_email_verified": True,
            },
        }
    )

    assert again.pk == first.pk
    assert again.email == "later@example.com"
    assert again.is_email_verified is True


@pytest.mark.django_db
def test_kakao_login_keeps_the_placeholder_when_the_email_belongs_to_someone_else():
    User.objects.create_user(email="taken@example.com", password="a-strong-pass-1", name="주인")
    first = _kakao_user_from({"id": 560, "kakao_account": {}})

    again = _kakao_user_from(
        {
            "id": 560,
            "kakao_account": {
                "email": "taken@example.com",
                "is_email_valid": True,
                "is_email_verified": True,
            },
        }
    )

    assert again.pk == first.pk
    assert again.email == "kakao_560@users.noreply.expirynote"
