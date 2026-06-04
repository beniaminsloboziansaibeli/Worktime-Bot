from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timedelta
from functools import lru_cache

import pytz

from models import WorkSession


@lru_cache(maxsize=1)
def get_timezone():
    """Returnează timezone-ul configurat în .env."""
    import os

    timezone_name = os.getenv("TIMEZONE", "Europe/Chisinau")
    try:
        return pytz.timezone(timezone_name)
    except Exception:
        return pytz.timezone("UTC")


def get_current_time() -> datetime:
    """Returnează momentul curent în timezone-ul aplicației."""
    return datetime.now(get_timezone())


def to_storage_datetime(value: datetime) -> datetime:
    """Normalizează un datetime pentru stocare în SQLite fără timezone."""
    if value.tzinfo is not None:
        return value.astimezone(get_timezone()).replace(tzinfo=None)
    return value


def _to_naive_local(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(get_timezone()).replace(tzinfo=None)
    return value


def calculate_work_hours(session: WorkSession) -> tuple[float, int]:
    """Calculează orele lucrate și minutele de pauză pentru o sesiune."""
    start_time = _to_naive_local(session.start_time)
    end_time = _to_naive_local(session.end_time) or _to_naive_local(get_current_time())
    break_start = _to_naive_local(session.break_start)
    break_end = _to_naive_local(session.break_end)

    if start_time is None or end_time is None:
        return 0.0, 0

    total_worked_minutes = max(0, int((end_time - start_time).total_seconds() // 60))

    break_minutes = 0
    if break_start is not None:
        effective_break_end = break_end or end_time
        break_minutes = max(0, int((effective_break_end - break_start).total_seconds() // 60))

    worked_minutes = max(0, total_worked_minutes - break_minutes)
    worked_hours = round(worked_minutes / 60.0, 2)
    return worked_hours, break_minutes


def format_duration(total_minutes: int) -> str:
    """Formatează o durată în formatul 8h 30m."""
    total_minutes = max(0, int(total_minutes))
    hours, minutes = divmod(total_minutes, 60)
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    return f"{minutes}m"


def get_week_range(reference_date: date) -> tuple[date, date]:
    """Returnează intervalul luni-duminică pentru săptămâna curentă."""
    start_of_week = reference_date - timedelta(days=reference_date.weekday())
    end_of_week = start_of_week + timedelta(days=6)
    return start_of_week, end_of_week


def get_month_range(reference_date: date) -> tuple[date, date]:
    """Returnează prima și ultima zi din luna curentă."""
    last_day = monthrange(reference_date.year, reference_date.month)[1]
    start_of_month = reference_date.replace(day=1)
    end_of_month = reference_date.replace(day=last_day)
    return start_of_month, end_of_month


def format_datetime_hm(value: datetime | None) -> str:
    if value is None:
        return "-"
    return _to_naive_local(value).strftime("%H:%M")


def format_datetime_ymd(value: datetime | None) -> str:
    if value is None:
        return "-"
    return _to_naive_local(value).strftime("%d.%m.%Y %H:%M")
