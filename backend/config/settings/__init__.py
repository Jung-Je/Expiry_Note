"""dev/prod 중 어느 settings 모듈을 쓸지 고른다.

DJANGO_ENV_FILE이 ".env.prod"면 prod.py, 그 밖엔 dev.py를 쓴다. 그래서 manage.py, wsgi,
asgi, pytest는 모두 DJANGO_SETTINGS_MODULE=config.settings만 가리키면 된다.
"""

import os

if os.environ.get("DJANGO_ENV_FILE") == ".env.prod":
    from .prod import *  # noqa: F401,F403
else:
    from .dev import *  # noqa: F401,F403
