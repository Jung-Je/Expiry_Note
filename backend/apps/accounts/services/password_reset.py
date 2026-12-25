from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode

from apps.accounts.models import User
from apps.accounts.services.email import send_password_reset_email
from apps.accounts.services.token_revocation import revoke_all_tokens
from apps.core.services.login_failures import API_LOGIN_SCOPE, account_key, clear_failures


class InvalidResetToken(Exception):
    pass


def request_password_reset(*, email: str) -> None:
    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        # 가입 여부를 노출하지 않기 위해 존재하지 않아도 조용히 종료한다.
        return

    send_password_reset_link(user)


def send_password_reset_link(user: User) -> None:
    """재설정 링크가 담긴 메일을 보낸다. 관리자가 회원 대신 보낼 때도 쓴다."""
    token = default_token_generator.make_token(user)
    send_password_reset_email(user, token)


def confirm_password_reset(*, uid: str, token: str, new_password: str) -> User:
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
        raise InvalidResetToken from exc

    if not default_token_generator.check_token(user, token):
        raise InvalidResetToken

    user.set_password(new_password)
    user.save(update_fields=["password"])
    revoke_all_tokens(user)
    # 남이 일부러 틀려서 막아 둔 계정이라도 메일을 확인한 주인은 바로 로그인할 수 있게 한다.
    clear_failures([account_key(API_LOGIN_SCOPE, user.email)])
    return user
