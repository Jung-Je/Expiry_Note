"""API 예외 응답. DRF 기본 처리에 요청 제한(429) 문구만 사람이 읽기 쉽게 바꾼다."""

import math

from rest_framework.exceptions import Throttled
from rest_framework.views import exception_handler as drf_exception_handler


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is not None and isinstance(exc, Throttled):
        # 기본 문구는 "3599 초 후에 사용 가능합니다."처럼 초 단위라 읽기 어렵다.
        # Retry-After 헤더는 DRF가 그대로 남긴다.
        response.data = {"detail": throttled_message(exc.wait)}
    return response


def throttled_message(wait: float | None) -> str:
    """요청 제한에 걸렸을 때 보여 줄 문구. wait는 다시 요청할 수 있을 때까지 남은 초."""
    if wait is None:
        return "요청이 너무 많아요. 잠시 후 다시 시도해주세요."
    seconds = math.ceil(wait)
    if seconds < 60:
        return f"요청이 너무 많아요. {seconds}초 뒤에 다시 시도해주세요."
    minutes = math.ceil(seconds / 60)
    if minutes < 60:
        return f"요청이 너무 많아요. 약 {minutes}분 뒤에 다시 시도해주세요."
    hours = math.ceil(minutes / 60)
    return f"요청이 너무 많아요. 약 {hours}시간 뒤에 다시 시도해주세요."
