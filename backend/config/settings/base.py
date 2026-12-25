"""dev/prod가 함께 상속하는 기본 설정."""

import os
from datetime import timedelta
from pathlib import Path

import environ

# config/settings/ 아래라 backend/까지 3단계 올라간다.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
)
# 파일은 선택이다. 배포 환경은 환경 변수를 직접 넣는다.
DJANGO_ENV_FILE = os.environ.get("DJANGO_ENV_FILE", ".env.dev")
environ.Env.read_env(BASE_DIR / ".envs" / DJANGO_ENV_FILE)

# 메일 속 링크(이메일 인증, 비밀번호 재설정)에 쓴다. 끝에 /를 붙이지 않는다.
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")


SECRET_KEY = env("DJANGO_SECRET_KEY", default="django-insecure-change-me-in-.env")

DEBUG = env("DJANGO_DEBUG", default=True)

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "apps.core",
    "apps.accounts",
    "apps.items",
    "apps.notifications",
    "apps.billing",
    "apps.support",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Caddy는 TLS만 맡고 정적 파일(admin CSS/JS)은 gunicorn이 WhiteNoise로 서빙한다.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

AUTH_USER_MODEL = "accounts.User"

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


DATABASES = {
    "default": {
        "ENGINE": env("DB_ENGINE", default="django.db.backends.postgresql"),
        "NAME": env("DB_NAME", default="expiry_note_dev"),
        "USER": env("DB_USER", default="postgres"),
        "PASSWORD": env("DB_PASSWORD", default=""),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="5432"),
        "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=60),
    },
}


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


LANGUAGE_CODE = "ko-kr"

TIME_ZONE = "Asia/Seoul"

USE_I18N = True

USE_TZ = True


STATIC_URL = "static/"
# collectstatic(이미지 빌드 때)이 모으는 곳. runserver는 쓰지 않는다.
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}


DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


REST_FRAMEWORK = {
    # 요청 제한(429) 문구를 "약 N분 뒤"처럼 바꾼다. 나머지 오류는 DRF 기본 그대로.
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # throttle_scope가 없는 뷰는 통과해서 전역으로 켜도 된다. 브루트포스·이메일
    # 존재 확인·스팸 가입을 IP 기준으로 막는다.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "auth-login": "10/min",
        "auth-signup": "20/hour",
        "auth-kakao-login": "10/min",
        "auth-password-reset-request": "5/hour",
        "auth-password-reset-confirm": "10/hour",
        "auth-email-verify": "10/hour",
        # 인증 메일 재발송. Gmail 일일 발송 한도를 지키려고 낮게 둔다.
        "auth-email-verify-resend": "5/hour",
        "auth-password-change": "20/hour",
        "auth-token-refresh": "30/min",
        # 결제 시도 남용/카드 대입 공격 방지.
        "billing-subscribe": "10/min",
        # 문의 스팸/메일 폭탄 방지.
        "support-inquiry": "5/hour",
    },
}


# Django admin(/admin/) 로그인은 DRF를 거치지 않아 따로 막는다(apps/core/views/admin_login.py).
# IP별, 계정별로 이 창 안에서 이만큼 실패하면 창이 끝날 때까지 로그인을 받지 않는다.
ADMIN_LOGIN_FAILURE_LIMIT = env.int("ADMIN_LOGIN_FAILURE_LIMIT", default=5)
ADMIN_LOGIN_FAILURE_WINDOW_SECONDS = env.int("ADMIN_LOGIN_FAILURE_WINDOW_SECONDS", default=15 * 60)

# API 로그인의 계정별 실패 제한(IP별 시도 제한은 위의 "auth-login" throttle). 남이 일부러 틀려서
# 주인을 막을 수 있어 admin보다 넉넉히 둔다. 비밀번호를 재설정하면 바로 풀린다.
LOGIN_ACCOUNT_FAILURE_LIMIT = env.int("LOGIN_ACCOUNT_FAILURE_LIMIT", default=10)
LOGIN_ACCOUNT_FAILURE_WINDOW_SECONDS = env.int(
    "LOGIN_ACCOUNT_FAILURE_WINDOW_SECONDS", default=15 * 60
)


SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    # 하나가 새도 다른 하나가 안전하게 SECRET_KEY와 따로 둔다(없으면 SECRET_KEY).
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
}


# 카카오 키는 프론트로 넘기면 안 된다. client_secret은 카카오 앱에서 켰을 때만 필요하다.
KAKAO_REST_API_KEY = env("KAKAO_REST_API_KEY", default="")
KAKAO_CLIENT_SECRET = env("KAKAO_CLIENT_SECRET", default="")


# 토스 CLIENT_KEY는 공개 키, SECRET_KEY는 프론트로 넘기면 안 된다.
TOSS_CLIENT_KEY = env("TOSS_CLIENT_KEY", default="")
TOSS_SECRET_KEY = env("TOSS_SECRET_KEY", default="")


JWT_REFRESH_COOKIE_NAME = "refresh_token"
JWT_REFRESH_COOKIE_PATH = "/api/v1/auth/"
JWT_REFRESH_COOKIE_SAMESITE = "Lax"
# http://localhost에선 Secure 쿠키가 저장되지 않아 DEBUG일 때 끈다.
JWT_REFRESH_COOKIE_SECURE = env.bool("JWT_REFRESH_COOKIE_SECURE", default=not DEBUG)


CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=["http://localhost:5173"],
)
# refresh 쿠키를 보내려면 필요하다. 허용 출처가 명시 목록이라 안전하다.
CORS_ALLOW_CREDENTIALS = True


# 기본은 콘솔 백엔드(메일 대신 콘솔 출력), 운영은 Gmail SMTP.

EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.console.EmailBackend",
)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="no-reply@expirynote.local")

EMAIL_HOST = env("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
# 비밀번호는 로그인 비밀번호가 아니라 Google "앱 비밀번호"(16자리)다.
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")

# 문의 알림을 받을 메일함. 없으면 DEFAULT_FROM_EMAIL로 보낸다.
SUPPORT_NOTIFY_EMAIL = env("SUPPORT_NOTIFY_EMAIL", default=DEFAULT_FROM_EMAIL)

# "default"는 rate limit용이고 prod.py가 Redis로 바꾼다. "item_stats"는 통계 전용이고
# IGNORE_EXCEPTIONS라 Redis가 꺼져 있어도 캐시만 건너뛴다.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    },
    "item_stats": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://127.0.0.1:6379/0"),
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
            "IGNORE_EXCEPTIONS": True,
        },
    },
}

# Redis 장애 때 통계 캐시만 끄는 스위치.
ITEM_STATS_CACHE_ENABLED = env.bool("DJANGO_ITEM_STATS_CACHE_ENABLED", default=True)
