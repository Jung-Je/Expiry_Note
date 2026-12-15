"""카카오 로그인.

프론트는 카카오 JS SDK로 인가 코드만 받아 넘긴다. 토큰 교환에 필요한 client_secret은
브라우저로 넘길 수 없어서 교환은 백엔드가 하고, 사용자 정보 API로 확인한 뒤 로컬 사용자와
연결하거나 만든다.
"""

import requests
from django.conf import settings
from django.db import transaction

from apps.accounts.models import User

KAKAO_TOKEN_URL = "https://kauth.kakao.com/oauth/token"
KAKAO_USER_INFO_URL = "https://kapi.kakao.com/v2/user/me"


class InvalidKakaoCode(Exception):
    pass


class InvalidKakaoToken(Exception):
    pass


class InactiveKakaoUser(Exception):
    pass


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
    return response.json()["access_token"]


def fetch_kakao_profile(access_token: str) -> dict:
    response = requests.get(
        KAKAO_USER_INFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=5,
    )
    if response.status_code != 200:
        raise InvalidKakaoToken(response.text)
    return response.json()


def _ensure_active(user: User) -> None:
    # 카카오 로그인은 토큰을 직접 만들어서 simplejwt의 is_active 검사를 거치지 않는다.
    if not user.is_active:
        raise InactiveKakaoUser


@transaction.atomic
def get_or_create_kakao_user(access_token: str) -> User:
    """카카오 계정에 맞는 사용자를 찾거나 만든다.

    kakao_id로 먼저 찾고, 없으면 같은 이메일로 가입한 계정에 연결하고, 그래도 없으면
    비밀번호 없는 사용자를 만든다.

    Args:
        access_token: 카카오 access_token.

    Returns:
        로그인할 사용자.

    Raises:
        InvalidKakaoToken: 사용자 정보를 받지 못했을 때.
        InactiveKakaoUser: 관리자가 비활성화한 계정일 때.
    """
    profile = fetch_kakao_profile(access_token)
    kakao_id = str(profile["id"])
    kakao_account = profile.get("kakao_account", {})
    email = kakao_account.get("email")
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
        if name and user.name in ("", "카카오 사용자"):
            user.name = name
            user.save(update_fields=["name"])
        return user

    # 같은 이메일로 가입한 계정이면 연결만 한다(이름·가입 경로는 그대로).
    if email:
        user = User.objects.filter(email__iexact=email).first()
        if user is not None:
            _ensure_active(user)
            user.kakao_id = kakao_id
            user.save(update_fields=["kakao_id"])
            return user

    user = User(
        email=email or f"kakao_{kakao_id}@users.noreply.expirynote",
        name=name or "카카오 사용자",
        kakao_id=kakao_id,
        signup_source=User.SignupSource.KAKAO,
        is_email_verified=bool(email),
    )
    user.set_unusable_password()
    user.save()
    return user
