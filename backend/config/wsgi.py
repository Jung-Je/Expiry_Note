"""WSGI 진입점. 모듈 변수 ``application``을 내보낸다."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
