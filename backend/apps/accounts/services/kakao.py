"""카카오 로그인.

프론트는 카카오 JS SDK로 인가 코드만 받아 넘긴다. 토큰 교환에 필요한 client_secret은
브라우저로 넘길 수 없어서 교환은 백엔드가 하고, 사용자 정보 API로 확인한 뒤 로컬 사용자와
연결하거나 만든다.
"""

import requests
from django.conf import settings
from django.db import transaction

from apps.accounts.models import User
from apps.accounts.models.user import PLACEHOLDER_EMAIL_DOMAIN

KAKAO_TOKEN_URL = "https://kauth.kakao.com/oauth/token"
KAKAO_USER_INFO_URL = "https://kapi.kakao.com/v2/user/me"


class InvalidKakaoCode(Exception):
    pass


class InvalidKakaoToken(Exception):
    pass


class InactiveKakaoUser(Exception):
    pass


class UnverifiedEmailAccountExists(Exception):
    """같은 이메일로 가입했지만 아직 이메일 인증을 안 한 계정이 있다."""


def exchange_kakao_code(*, code: str, redirect_uri: str) -> str:
    """인가 코드를 access_token으로 교환한다.

    client_id는 JavaScript 키가 아니라 REST API 키다. client_secret은 카카오 앱에서 켜져
    있을 때만 필요해서 KAKAO_CLIENT_SECRET이 있을 때만 보낸다.

    Args:
        code: 프론트가 받은 인가 코드.
        redirect_uri: authorize() 때 쓴 redirect_uri.

    Returns:
        카카오 access_token.

    Raises:
        InvalidKakaoCode: 카카오가 교환을 거절했을 때.
    """
    payload = {
        "grant_type": "authorization_code",
        "client_id": settings.KAKAO_REST_API_KEY,
        "redirect_uri": redirect_uri,
        "code": code,
    }
    if settings.KAKAO_CLIENT_SECRET:
        payload["client_secret"] = settings.KAKAO_CLIENT_SECRET

    response = requests.post(KAKAO_TOKEN_URL, data=payload, timeout=5)
    if response.status_code != 200:
        raise InvalidKakaoCode(response.text)
    # 200인데 JSON이 아니거나 토큰이 없으면 KeyError로 500이 나지 않게 같은 실패로 본다.
    try:
        return response.json()["access_token"]
    except (ValueError, KeyError, TypeError) as exc:
        raise InvalidKakaoCode(response.text) from exc


def fetch_kakao_profile(access_token: str) -> dict:
    response = requests.get(
        KAKAO_USER_INFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=5,
    )
    if response.status_code != 200:
        raise InvalidKakaoToken(response.text)
    try:
        profile = response.json()
    except ValueError as exc:
        raise InvalidKakaoToken(response.text) from exc
    if not isinstance(profile, dict) or not profile.get("id"):
        raise InvalidKakaoToken(response.text)
    return profile


def _trusted_email(kakao_account: dict) -> str | None:
    """카카오가 유효하고 인증됐다고 한 이메일만 돌려준다.

    카카오계정에는 인증하지 않은 이메일도 적을 수 있다. 그런 이메일을 믿으면 남의 이메일을 적은
    카카오계정으로 그 사람의 계정에 연결해 로그인할 수 있으므로, 두 값이 모두 true가 아니면
    이메일이 없는 것으로 본다(카카오 문서의 is_email_valid, is_email_verified).
    """
    email = kakao_account.get("email")
    if not email:
        return None
    if kakao_account.get("is_email_valid") is not True:
        return None
    if kakao_account.get("is_email_verified") is not True:
        return None
    return email


def _ensure_active(user: User) -> None:
    # 카카오 로그인은 토큰을 직접 만들어서 simplejwt의 is_active 검사를 거치지 않는다.
    if not user.is_active:
        raise InactiveKakaoUser


@transaction.atomic
def get_or_create_kakao_user(access_token: str) -> User:
    """카카오 계정에 맞는 사용자를 찾거나 만든다.

    kakao_id로 먼저 찾고, 없으면 같은 이메일로 가입한 계정에 연결하고, 그래도 없으면
    비밀번호 없는 사용자를 만든다. 이메일은 카카오가 인증했다고 한 것만 쓴다(`_trusted_email`).

    Args:
        access_token: 카카오 access_token.

    Returns:
        로그인할 사용자.

    Raises:
        InvalidKakaoToken: 사용자 정보를 받지 못했을 때.
        InactiveKakaoUser: 관리자가 비활성화한 계정일 때.
        UnverifiedEmailAccountExists: 같은 이메일의 계정이 이메일 인증 전일 때.
    """
    profile = fetch_kakao_profile(access_token)
    kakao_id = str(profile["id"])
    kakao_account = profile.get("kakao_account", {})
    email = _trusted_email(kakao_account)
    # profile.nickname은 프로필 동의가 있어야 오고, properties.nickname은 동의 없이도 온다.
    name = (
        kakao_account.get("profile", {}).get("nickname")
        or profile.get("properties", {}).get("nickname")
        or ""
    )

    user = User.objects.filter(kakao_id=kakao_id).first()
    if user is not None:
        _ensure_active(user)
        # 예전에 닉네임을 못 받아 "카카오 사용자"로 저장된 이름만 고친다.
        update_fields = []
        if name and user.name in ("", "카카오 사용자"):
            user.name = name
            update_fields.append("name")
        # 가입 때는 카카오가 이메일을 인증해 주지 않아 가짜 주소를 받았더라도, 그 뒤에 인증된
        # 이메일이 오면 진짜 주소로 바꾼다. 다른 계정이 이미 쓰는 주소면 건드리지 않는다.
        if (
            email
            and not user.has_real_email
            and not User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists()
        ):
            user.email = email
            user.is_email_verified = True
            update_fields += ["email", "is_email_verified"]
        if update_fields:
            user.save(update_fields=update_fields)
        return user

    # 같은 이메일로 가입한 계정이면 연결만 한다(이름·가입 경로는 그대로).
    if email:
        user = User.objects.filter(email__iexact=email).first()
        if user is not None:
            _ensure_active(user)
            # 인증 안 된 계정은 그 이메일의 주인이 만들었다는 보장이 없다. 남이 피해자 이메일로
            # 먼저 가입해 두면, 연결 뒤 피해자가 쓰는 계정에 그 사람이 비밀번호로 들어올 수 있다.
            if not user.is_email_verified:
                raise UnverifiedEmailAccountExists
            user.kakao_id = kakao_id
            user.save(update_fields=["kakao_id"])
            return user

    user = User(
        email=email or f"kakao_{kakao_id}@{PLACEHOLDER_EMAIL_DOMAIN}",
        name=name or "카카오 사용자",
        kakao_id=kakao_id,
        signup_source=User.SignupSource.KAKAO,
        is_email_verified=bool(email),
    )
    user.set_unusable_password()
    user.save()
    return user
