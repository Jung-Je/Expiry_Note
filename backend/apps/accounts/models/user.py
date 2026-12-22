from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

# 카카오에서 이메일 제공에 동의하지 않은 회원에게 붙이는 가짜 주소의 도메인. 메일이 가지 않는다.
PLACEHOLDER_EMAIL_DOMAIN = "users.noreply.expirynote"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("이메일은 필수입니다.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_email_verified", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """이메일로 로그인하는 사용자.

    카카오로 처음 가입한 사용자는 비밀번호 없이(unusable password) 만든다.

    Attributes:
        is_email_verified: 이메일 인증을 마쳤는지. 로그인은 막지 않고 따로 추적한다.
        signup_source: 가입 경로. 소셜 가입자에게 비밀번호 기능을 숨기는 등 화면 분기에 쓴다.
        kakao_id: 카카오 계정과 연동된 경우에만 값이 있다.
    """

    class SignupSource(models.TextChoices):
        EMAIL = "email", "이메일"
        KAKAO = "kakao", "카카오"
        GOOGLE = "google", "구글"

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=50)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_email_verified = models.BooleanField(default=False)

    signup_source = models.CharField(
        max_length=20, choices=SignupSource.choices, default=SignupSource.EMAIL
    )

    kakao_id = models.CharField(max_length=64, unique=True, null=True, blank=True)

    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        app_label = "accounts"
        verbose_name = "user"
        verbose_name_plural = "users"

    def __str__(self) -> str:
        return self.email

    @property
    def has_real_email(self) -> bool:
        """메일을 실제로 받을 수 있는 주소인지. 카카오 가짜 주소면 False."""
        return not self.email.lower().endswith(f"@{PLACEHOLDER_EMAIL_DOMAIN}")
