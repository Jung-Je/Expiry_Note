from apps.accounts.models import User
from apps.accounts.services.token_revocation import revoke_all_tokens


def withdraw(user: User) -> None:
    """회원 탈퇴. 사용자와 그 데이터(항목, 알림 등)를 cascade로 지운다.

    OutstandingToken.user는 SET_NULL이라 토큰 행이 남으므로, 지우기 전에 블랙리스트에 올려
    탈퇴 후 재발급을 막는다.

    Args:
        user: 탈퇴할 사용자.
    """
    revoke_all_tokens(user)
    user.delete()
