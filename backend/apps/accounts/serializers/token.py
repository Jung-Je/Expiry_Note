from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer

from apps.accounts.serializers.auth import UserSerializer


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    """이메일 로그인. 응답에 사용자 정보를 얹어 프론트가 로그인 직후 바로 쓰게 한다."""

    def validate(self, attrs: dict) -> dict:
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class CookieTokenRefreshSerializer(TokenRefreshSerializer):
    """refresh를 httpOnly 쿠키에서 읽는다.

    바디에 refresh가 오면(테스트, 쿠키가 없는 호출) 그쪽을 먼저 쓴다. 새 refresh는 뷰가
    다시 쿠키로 심는다.
    """

    refresh = serializers.CharField(required=False)

    def validate(self, attrs: dict) -> dict:
        if not attrs.get("refresh"):
            cookie_name = settings.JWT_REFRESH_COOKIE_NAME
            attrs["refresh"] = self.context["request"].COOKIES.get(cookie_name, "")
        try:
            return super().validate(attrs)
        except ObjectDoesNotExist as exc:
            # 탈퇴한 사용자의 refresh 쿠키 — simplejwt의 DoesNotExist(500) 대신 401로.
            raise TokenError("User not found") from exc
