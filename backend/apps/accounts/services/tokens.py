from django.contrib.auth.tokens import PasswordResetTokenGenerator

from apps.accounts.models import User


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    """이메일 인증 토큰.

    해시에 비밀번호 대신 `is_email_verified`를 넣어서 인증이 끝나면 이전 토큰이 무효가 된다.
    """

    def _make_hash_value(self, user: User, timestamp: int) -> str:
        return f"{user.pk}{user.is_email_verified}{timestamp}"


email_verification_token_generator = EmailVerificationTokenGenerator()
