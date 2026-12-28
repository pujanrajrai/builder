import calendar
from datetime import date, timedelta


def add_months(start: date, months: int) -> date:
    """Calendar-aware month addition: Jan 31 + 1 month = Feb 28/29."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def add_duration(start: date, value: int, unit: str) -> date:
    if unit == "day":
        return start + timedelta(days=value)
    if unit == "month":
        return add_months(start, value)
    if unit == "year":
        return add_months(start, value * 12)
    raise ValueError(f"Unknown duration unit: {unit}")
