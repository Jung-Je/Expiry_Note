from apps.accounts.models import User
from apps.accounts.services.token_revocation import revoke_all_tokens


class InvalidCurrentPassword(Exception):
    pass


def change_password(user: User, *, current_password: str, new_password: str) -> None:
    """로그인한 사용자의 비밀번호를 현재 비밀번호로 확인하고 바꾼다.

    바꾸면 다른 기기의 refresh token도 모두 끊어서 탈취된 세션이 남지 않게 한다.

    Args:
        user: 사용자.
        current_password: 현재 비밀번호.
        new_password: 새 비밀번호.

    Raises:
        InvalidCurrentPassword: 현재 비밀번호가 틀렸을 때.
    """
    if not user.check_password(current_password):
        raise InvalidCurrentPassword
    user.set_password(new_password)
    user.save(update_fields=["password"])
    revoke_all_tokens(user)
