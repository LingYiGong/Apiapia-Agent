"""Timezone-aware next-run calculator for scheduled background tasks."""

from datetime import datetime, timedelta, timezone, tzinfo
import re
from typing import Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "Asia/Shanghai"
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

# Built-in fixed-offset fallback for environments lacking system tzdata (e.g. minimal Windows)
_FALLBACK_OFFSETS = {
    "utc": timezone.utc,
    "asia/shanghai": timezone(timedelta(hours=8)),
    "asia/taipei": timezone(timedelta(hours=8)),
    "asia/hong_kong": timezone(timedelta(hours=8)),
    "asia/singapore": timezone(timedelta(hours=8)),
    "asia/tokyo": timezone(timedelta(hours=9)),
    "asia/seoul": timezone(timedelta(hours=9)),
    "america/new_york": timezone(timedelta(hours=-5)),
    "america/los_angeles": timezone(timedelta(hours=-8)),
    "europe/london": timezone.utc,
}


def resolve_timezone(tz_name: Optional[str]) -> tzinfo:
    name = (tz_name or DEFAULT_TIMEZONE).strip() or DEFAULT_TIMEZONE
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return _FALLBACK_OFFSETS.get(name.lower(), timezone(timedelta(hours=8)))


def parse_hhmm(value: Optional[str]) -> Tuple[int, int]:
    raw = (value or "08:00").strip()
    m = TIME_RE.match(raw)
    if not m:
        return 8, 0
    return int(m.group(1)), int(m.group(2))


def parse_weekdays(raw: Optional[str | Iterable[int]]) -> List[int]:
    """Parse weekdays as sorted unique ISO integers 1..7 (1=Mon, 7=Sun)."""
    if raw is None:
        return [1, 2, 3, 4, 5]
    items: List[int] = []
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        for p in parts:
            try:
                v = int(p)
                if 1 <= v <= 7:
                    items.append(v)
            except ValueError:
                continue
    else:
        for p in raw:
            try:
                v = int(p)
                if 1 <= v <= 7:
                    items.append(v)
            except (TypeError, ValueError):
                continue
    unique = sorted(set(items))
    return unique if unique else [1, 2, 3, 4, 5]


def format_weekdays(days: Optional[Iterable[int]]) -> str:
    return ",".join(str(d) for d in parse_weekdays(days))


def compute_next_run_at(
    *,
    schedule_type: str,
    interval_minutes: Optional[int] = 60,
    schedule_time: Optional[str] = "08:00",
    schedule_weekdays: Optional[str | Iterable[int]] = None,
    tz_name: Optional[str] = DEFAULT_TIMEZONE,
    run_at: Optional[datetime] = None,
    after: Optional[datetime] = None,
) -> Optional[datetime]:
    """Return the next UTC datetime strictly after ``after`` (defaults to now)."""
    now_utc = (after or datetime.now(timezone.utc)).astimezone(timezone.utc)
    stype = (schedule_type or "daily").lower().strip()

    if stype == "once":
        if run_at is None:
            return now_utc + timedelta(minutes=1)
        target = run_at if run_at.tzinfo else run_at.replace(tzinfo=resolve_timezone(tz_name))
        target_utc = target.astimezone(timezone.utc)
        return target_utc if target_utc > now_utc else None

    if stype == "interval":
        mins = max(5, min(int(interval_minutes or 60), 43200))
        return now_utc + timedelta(minutes=mins)

    tz = resolve_timezone(tz_name)
    local_now = now_utc.astimezone(tz)
    hour, minute = parse_hhmm(schedule_time)

    if stype == "daily":
        candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local_now:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc)

    if stype == "weekly":
        days = set(parse_weekdays(schedule_weekdays))
        for offset in range(0, 8):
            day_dt = local_now + timedelta(days=offset)
            if day_dt.isoweekday() not in days:
                continue
            candidate = day_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if candidate > local_now:
                return candidate.astimezone(timezone.utc)
        return (local_now + timedelta(days=7)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        ).astimezone(timezone.utc)

    return now_utc + timedelta(hours=1)
