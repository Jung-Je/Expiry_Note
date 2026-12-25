"""로그인 실패 횟수 세기. 비밀번호 대입을 막는 데 쓴다.

DRF throttle은 시도를 IP별로만 센다. 그래서 IP를 바꿔 가며 한 계정을 노리면 막히지 않는다.
여기서는 실패만 세고, 계정 기준으로도 셀 수 있다. 첫 실패부터 창(window)이 시작되고,
창 안에서 limit번 실패하면 창이 끝날 때까지 막는다. 운영에선 default 캐시가 Redis라
gunicorn 워커끼리 횟수를 공유한다.

scope로 쓰는 곳(Django admin, API 로그인)을 나눠서 한쪽 실패가 다른 쪽을 막지 않게 한다.
"""

import hashlib
import math
import time

from django.core.cache import cache
from django.http import HttpRequest
from rest_framework.throttling import BaseThrottle

_KEY_PREFIX = "login-failures"

# 이메일 로그인 API의 scope. 비밀번호를 재설정하면 이 scope의 계정 횟수를 지운다.
API_LOGIN_SCOPE = "api"


def ip_key(scope: str, request: HttpRequest) -> str:
    # API throttle과 같은 방식으로 IP를 읽는다(Caddy가 넣은 X-Forwarded-For).
    return f"{_KEY_PREFIX}:{scope}:ip:{BaseThrottle().get_ident(request)}"


def account_key(scope: str, username: object) -> str | None:
    """계정 기준 키. 대소문자를 구분하지 않는다. 아이디가 비었거나 문자열이 아니면 None."""
    if not isinstance(username, str) or not username.strip():
        return None
    # 캐시 키에 아무 문자열이나 넣지 않게 해시한다.
    digest = hashlib.sha256(username.strip().lower().encode()).hexdigest()
    return f"{_KEY_PREFIX}:{scope}:account:{digest}"


def seconds_blocked(keys: list[str], *, limit: int) -> float | None:
    """막혀 있으면 풀릴 때까지 남은 초. 안 막혔으면 None."""
    now = time.time()
    waits = [
        entry["until"] - now
        for entry in (cache.get(key) for key in keys)
        if entry and entry["count"] >= limit and entry["until"] > now
    ]
    return max(waits) if waits else None


def record_failure(keys: list[str], *, window_seconds: int) -> None:
    now = time.time()
    for key in keys:
        entry = cache.get(key)
        if not entry or entry["until"] <= now:
            entry = {"count": 0, "until": now + window_seconds}
        entry["count"] += 1
        cache.set(key, entry, timeout=math.ceil(entry["until"] - now))


def clear_failures(keys: list[str]) -> None:
    cache.delete_many(keys)
