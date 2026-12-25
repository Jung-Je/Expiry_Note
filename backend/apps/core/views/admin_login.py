"""Django admin(`/admin/`) 로그인 실패 횟수 제한.

API 로그인은 DRF throttle이 막지만 Django admin 로그인 화면은 DRF를 거치지 않아서 비밀번호를
무제한으로 대입할 수 있었다. 스태프 계정이 노리는 곳이라 실패를 IP별, 계정별로 세서 막는다
(`apps.core.services.login_failures`). 성공한 로그인은 세지 않는다.
"""

import math

from django.conf import settings
from django.contrib import admin
from django.http import HttpRequest, HttpResponse

from apps.core.exceptions import throttled_message
from apps.core.services.login_failures import (
    account_key,
    clear_failures,
    ip_key,
    record_failure,
    seconds_blocked,
)

_SCOPE = "admin"


def admin_login(request: HttpRequest, extra_context: dict | None = None) -> HttpResponse:
    """admin.site.login 앞에서 실패 횟수를 확인한다. 막혀 있으면 비밀번호를 확인하지 않고 429."""
    if request.method != "POST":
        return admin.site.login(request, extra_context)

    user_key = account_key(_SCOPE, request.POST.get("username"))
    keys = [key for key in (ip_key(_SCOPE, request), user_key) if key]
    wait = seconds_blocked(keys, limit=settings.ADMIN_LOGIN_FAILURE_LIMIT)
    if wait is not None:
        response = HttpResponse(
            throttled_message(wait), status=429, content_type="text/plain; charset=utf-8"
        )
        response["Retry-After"] = str(math.ceil(wait))
        return response

    response = admin.site.login(request, extra_context)
    # 실패하면 오류와 함께 폼을 다시 그리고(200), 성공하면 리다이렉트한다.
    if response.status_code == 200:
        record_failure(keys, window_seconds=settings.ADMIN_LOGIN_FAILURE_WINDOW_SECONDS)
    elif user_key:
        clear_failures([user_key])
    return response
