import calendar
from datetime import date


def add_months(day: date, months: int) -> date:
    """`day`가 속한 달에서 `months`달 뒤(음수면 앞) 달의 1일.

    Args:
        day: 기준 날짜.
        months: 옮길 달 수.

    Returns:
        그 달의 1일.
    """
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    return day.replace(year=year, month=month, day=1)


def shift_months_keeping_day(day: date, months: int, *, preferred_day: int) -> date:
    """`day`에서 `months`달 뒤의 같은 날. 그 달에 그 날이 없으면 말일로 당긴다.

    Args:
        day: 기준 날짜.
        months: 옮길 달 수(음수면 앞).
        preferred_day: 원래 결제 일(예: 31). 2월에 28일로 당겨진 뒤에도 다음 달엔 31일로
            돌아오게 한다.

    Returns:
        옮긴 날짜.
    """
    first = add_months(day, months)
    last_day = calendar.monthrange(first.year, first.month)[1]
    return first.replace(day=min(preferred_day, last_day))
