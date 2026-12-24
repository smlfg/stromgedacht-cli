"""Zeit- und Datumshelfer für Europe/Berlin."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")

_ISO_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(\.\d+)?(.*)$"
)


def parse_iso_datetime(text: str) -> datetime:
    s = str(text).strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    match = _ISO_RE.match(s)
    if match:
        base, frac, rest = match.groups()
        if frac:
            digits = frac[1:][:6].ljust(6, "0")
            s = f"{base}.{digits}{rest}"
    return datetime.fromisoformat(s)


def parse_iso_local(text: str) -> datetime:
    dt = parse_iso_datetime(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def parse_date_strict(text: str) -> date:
    s = str(text).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise ValueError(f"ungültiges Datum: {text!r}")
    return date.fromisoformat(s)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime(day.year, day.month, day.day, 0, 0, 0, tzinfo=TZ)
    end = datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=TZ)
    return start, end


def to_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def format_dt(dt: datetime) -> str:
    return to_local(dt).strftime("%d.%m.%Y %H:%M")


def floor_15(dt: datetime) -> datetime:
    local = to_local(dt)
    minute = (local.minute // 15) * 15
    return local.replace(minute=minute, second=0, microsecond=0)


def duration_minutes(start: datetime, end: datetime) -> int:
    seconds = (end - start).total_seconds()
    if seconds <= 0:
        return 0
    return int(seconds // 60)


def add_days(day: date, days: int) -> date:
    return day + timedelta(days=days)
