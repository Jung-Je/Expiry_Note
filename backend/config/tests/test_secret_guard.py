import pytest
from django.core.exceptions import ImproperlyConfigured

from config.secret_guard import validate_secret_key

STRONG = "q8#Lr2!vZp0@xN5^tK9&wB3*mH7(cJ1)dF6_gS4+yE8=uA2-oI0"


def test_accepts_strong_random_key():
    validate_secret_key("DJANGO_SECRET_KEY", STRONG)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "django-insecure-change-me-in-.env",
        "django-insecure-" + STRONG,
        "short-but-random-Xy9!",
        "a" * 80,
    ],
)
def test_rejects_default_or_weak_key(value):
    with pytest.raises(ImproperlyConfigured):
        validate_secret_key("DJANGO_SECRET_KEY", value)
