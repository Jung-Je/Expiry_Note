import calendar
from datetime import date


def add_months(day: date, months: int) -> date:
    """`day`가 속한 달로부터 `months`만큼 뒤(음수면 앞) 달의 1일.

    stats·calendar 서비스가 함께 쓴다 — 둘 다 같은 월 경계 기준으로
    집계해야 하기 때문이다.
    """
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    return day.replace(year=year, month=month, day=1)


def shift_months_keeping_day(day: date, months: int, *, preferred_day: int) -> date:
    """`day`로부터 `months`달 뒤 같은 날짜. 그 달에 그 날이 없으면 말일로 당긴다.

    `preferred_day`는 원래 결제일(예: 31) — 2월에 28일로 당겨진 뒤에도
    다음 달엔 다시 31일로 돌아오게 하는 기준이다.
    """
    first = add_months(day, months)
    last_day = calendar.monthrange(first.year, first.month)[1]
    return first.replace(day=min(preferred_day, last_day))
