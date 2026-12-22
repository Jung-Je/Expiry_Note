from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode

from apps.accounts.models import User
from apps.accounts.services.email import send_verification_email
from apps.accounts.services.tokens import email_verification_token_generator


class InvalidVerificationToken(Exception):
    pass


class CannotResendVerification(Exception):
    """인증 메일을 다시 보낼 수 없는 계정. 메시지를 그대로 사용자에게 보여 준다."""


def resend_verification_email(user: User) -> None:
    """가입 때 받은 인증 메일을 잃어버렸거나 링크가 만료된 회원에게 새 링크를 보낸다.

    토큰은 인증 여부와 발급 시각으로 만들어져서, 새로 보내도 예전 링크는 만료 전까지 쓸 수 있다.
    """
    if user.is_email_verified:
        raise CannotResendVerification("이미 인증된 이메일입니다.")
    if not user.has_real_email:
        raise CannotResendVerification(
            "카카오에서 이메일을 받지 않아 인증 메일을 보낼 수 없습니다."
        )

    token = email_verification_token_generator.make_token(user)
    send_verification_email(user, token)


def verify_email(*, uid: str, token: str) -> User:
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
        raise InvalidVerificationToken from exc

    if not email_verification_token_generator.check_token(user, token):
        raise InvalidVerificationToken

    user.is_email_verified = True
    user.save(update_fields=["is_email_verified"])
    return user
