"""배포 설정에서 서명 키가 기본값이거나 약하면 서버를 띄우지 않는다.

SECRET_KEY와 JWT 서명 키로 세션·비밀번호 재설정 링크·JWT를 서명한다. base.py의 기본값은
저장소에 공개돼 있어서, .env.prod에 키를 빠뜨린 채 배포하면 누구나 토큰을 위조할 수 있다.
Django의 `check --deploy`도 같은 걸 보지만 경고일 뿐이고 직접 돌려야 해서 여기서 막는다.
"""

from django.core.exceptions import ImproperlyConfigured

MIN_KEY_LENGTH = 50
INSECURE_PREFIX = "django-insecure"


def validate_secret_key(name: str, value: str) -> None:
    """키가 기본값이거나 짧거나 글자 종류가 너무 적으면 ImproperlyConfigured를 던진다."""
    if not value or value.startswith(INSECURE_PREFIX):
        raise ImproperlyConfigured(f"{name}가 기본값입니다. .env.prod에 무작위 키를 넣으세요.")
    if len(value) < MIN_KEY_LENGTH or len(set(value)) < 5:
        raise ImproperlyConfigured(
            f"{name}가 너무 약합니다. {MIN_KEY_LENGTH}자 이상의 무작위 문자열을 쓰세요."
        )
