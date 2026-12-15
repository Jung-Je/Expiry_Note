from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.accounts.models import User


def revoke_all_tokens(user: User) -> None:
    """사용자에게 발급된 모든 refresh token을 블랙리스트에 올린다.

    비밀번호 변경·재설정, 탈퇴처럼 다른 기기의 세션까지 끊어야 할 때 쓴다. access token은
    짧게 살다 만료되고, refresh를 막아 재발급을 끊는다.

    Args:
        user: 사용자.
    """
    outstanding = OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True)
    BlacklistedToken.objects.bulk_create(
        (BlacklistedToken(token=token) for token in outstanding),
        ignore_conflicts=True,
    )
