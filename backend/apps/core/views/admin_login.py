"""Django admin(`/admin/`) 로그인 실패 횟수 제한.

API 로그인은 DRF throttle이 막지만 Django admin 로그인 화면은 DRF를 거치지 않아서 비밀번호를
무제한으로 대입할 수 있었다. 스태프 계정이 노리는 곳이라 실패를 IP별, 계정별로 세서 막는다.
IP를 바꿔 가며 한 계정을 노리는 경우까지 막으려고 계정 기준도 함께 센다.

성공한 로그인은 세지 않는다. 운영에선 default 캐시가 Redis라 gunicorn 워커끼리 횟수를 공유한다.
"""

import hashlib
import math
import time

from django.conf import settings
from django.contrib import admin
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from rest_framework.throttling import BaseThrottle

from apps.core.exceptions import throttled_message

_KEY_PREFIX = "admin-login-failures"


def _failure_keys(request: HttpRequest) -> tuple[str, str | None]:
    """(IP 키, 계정 키). 입력한 아이디가 없으면 계정 키는 None."""
    # API throttle과 같은 방식으로 IP를 읽는다(Caddy가 넣은 X-Forwarded-For).
    ip_key = f"{_KEY_PREFIX}:ip:{BaseThrottle().get_ident(request)}"
    username = request.POST.get("username", "").strip().lower()
    if not username:
        return ip_key, None
    # 캐시 키에 아무 문자열이나 넣지 않게 해시한다.
    digest = hashlib.sha256(username.encode()).hexdigest()
    return ip_key, f"{_KEY_PREFIX}:user:{digest}"


def _seconds_blocked(keys: list[str]) -> float | None:
    """막혀 있으면 풀릴 때까지 남은 초. 안 막혔으면 None."""
    now = time.time()
    waits = [
        entry["until"] - now
        for entry in (cache.get(key) for key in keys)
        if entry and entry["count"] >= settings.ADMIN_LOGIN_FAILURE_LIMIT and entry["until"] > now
    ]
    return max(waits) if waits else None


def _record_failure(keys: list[str]) -> None:
    # 첫 실패부터 창이 시작된다. 창이 지나면 처음부터 다시 센다.
    now = time.time()
    for key in keys:
        entry = cache.get(key)
        if not entry or entry["until"] <= now:
            entry = {"count": 0, "until": now + settings.ADMIN_LOGIN_FAILURE_WINDOW_SECONDS}
        entry["count"] += 1
        cache.set(key, entry, timeout=math.ceil(entry["until"] - now))


def admin_login(request: HttpRequest, extra_context: dict | None = None) -> HttpResponse:
    """admin.site.login 앞에서 실패 횟수를 확인한다. 막혀 있으면 비밀번호를 확인하지 않고 429."""
    if request.method != "POST":
        return admin.site.login(request, extra_context)

    ip_key, user_key = _failure_keys(request)
    keys = [key for key in (ip_key, user_key) if key]
    wait = _seconds_blocked(keys)
    if wait is not None:
        response = HttpResponse(
            throttled_message(wait), status=429, content_type="text/plain; charset=utf-8"
        )
        response["Retry-After"] = str(math.ceil(wait))
        return response

    response = admin.site.login(request, extra_context)
    # 실패하면 오류와 함께 폼을 다시 그리고(200), 성공하면 리다이렉트한다.
    if response.status_code == 200:
        _record_failure(keys)
    elif user_key:
        cache.delete(user_key)
    return response
