"""배포(또는 배포에 준하는 로컬 테스트)용 설정. base.py + .envs/.env.prod."""

from config.secret_guard import validate_secret_key

from .base import *  # noqa: F401,F403

DEBUG = False

# Caddy가 TLS를 끝내고 HTTP로 넘겨서, 이 헤더를 믿지 않으면 SSL 리다이렉트가 무한 반복된다.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# HTTPS 하드닝(`check --deploy` 항목). 로컬 http 테스트 땐 .env.prod에서 끈다.
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
# HSTS는 30일부터 늘린다. PRELOAD는 되돌리기 어려워 기본으로 끈다.
SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=60 * 60 * 24 * 30)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", default=True)
SECURE_HSTS_PRELOAD = env.bool("DJANGO_SECURE_HSTS_PRELOAD", default=False)
SESSION_COOKIE_SECURE = env.bool("DJANGO_SESSION_COOKIE_SECURE", default=True)
CSRF_COOKIE_SECURE = env.bool("DJANGO_CSRF_COOKIE_SECURE", default=True)
# base.py 기본값은 DJANGO_DEBUG를 따라가서, .env.prod에 그 값이 빠지면 꺼진다.
JWT_REFRESH_COOKIE_SECURE = env.bool("JWT_REFRESH_COOKIE_SECURE", default=True)

# rate limit 카운트를 워커끼리 공유하려고 default 캐시를 Redis로 바꾼다.
# 통째로 바꾸면 base.py의 "item_stats"가 사라져서 병합한다.
CACHES = {
    **CACHES,
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://redis:6379/0"),
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    },
}

# 키를 빠뜨리고 배포하면 공개된 기본값으로 서명하게 되므로 아예 뜨지 않게 한다.
validate_secret_key("DJANGO_SECRET_KEY", SECRET_KEY)
validate_secret_key("JWT_SIGNING_KEY", SIMPLE_JWT["SIGNING_KEY"])
