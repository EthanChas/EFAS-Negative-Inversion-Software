"""The times in the Geotagging module: a photo's time, the offset between what the camera said and the real time, and the camera's time zone.

After darktable's geotagging module (src/libs/geotagging.c, GPL-3.0). A camera writes its own clock, with no time zone; a GPS writes UTC. To match a photo to a track the camera's time is read
in the camera's time zone, moved by the offset, and turned into UTC."""
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

SHOWN = "%Y:%m:%d %H:%M:%S"
STORED = "%Y-%m-%d %H:%M:%S"
MAX_OFFSET = timedelta(days=9999, hours=23, minutes=59, seconds=59)     # past this the offset is not valid
_TIME = re.compile(r"^\s*(\d{4})[:\-/](\d{1,2})[:\-/](\d{1,2})[ T](\d{1,2}):(\d{1,2}):(\d{1,2})(?:\.(\d{1,6}))?\s*$")
_OFFSET = re.compile(r"^\s*([+-]?)\s*(?:(\d+)\s+)?(\d+):(\d{1,2}):(\d{1,2})(?:\.(\d{1,6}))?\s*$")


def parse_time(text: str) -> datetime | None:
    """A photo's time as a plain (zone-less) time, from 'YYYY:MM:DD hh:mm:ss[.sss]' (also with dashes); None when it is not one."""
    match = _TIME.match(text or "")
    if not match:
        return None
    y, mo, d, h, mi, s, frac = match.groups()
    try:
        return datetime(int(y), int(mo), int(d), int(h), int(mi), int(s), int((frac or "0").ljust(6, "0")))
    except ValueError:
        return None


def show_time(when: datetime, milliseconds: bool = False) -> str:
    text = when.strftime(SHOWN)
    return f"{text}.{when.microsecond // 1000:03d}" if milliseconds else text


def store_time(when: datetime) -> str:
    return when.strftime(STORED)


def parse_offset(text: str) -> timedelta | None:
    """An offset from '[-]dd hh:mm:ss[.sss]' (the days may be left out); None when it is not one."""
    match = _OFFSET.match(text or "")
    if not match:
        return None
    sign, days, h, mi, s, frac = match.groups()
    delta = timedelta(days=int(days or 0), hours=int(h), minutes=int(mi), seconds=int(s), microseconds=int((frac or "0").ljust(6, "0")))
    return -delta if sign == "-" else delta


def show_offset(delta: timedelta, milliseconds: bool = False) -> str:
    total = abs(delta)
    days, rest = total.days, total - timedelta(days=total.days)
    hours, rest = divmod(rest.seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    text = f"{'-' if delta < timedelta(0) else ''}{days:02d} {hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{text}.{total.microseconds // 1000:03d}" if milliseconds else text


def offset_valid(delta: timedelta) -> bool:
    return abs(delta) <= MAX_OFFSET


def zone(name: str):
    """The time zone with this name; UTC when it is empty or unknown."""
    if not name or name.upper() == "UTC":
        return timezone.utc
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return timezone.utc


def zone_ok(name: str) -> bool:
    return bool(name) and (name.upper() == "UTC" or name in available_timezones())


def zones() -> list[str]:
    """Every time zone a camera can be set to, A to Z, UTC first."""
    return ["UTC"] + sorted(z for z in available_timezones() if z != "UTC")


def to_utc(taken: datetime, tz_name: str, offset: timedelta = timedelta(0)) -> datetime:
    """A photo's time (read in the camera's time zone) with the offset added, as a UTC time."""
    return (taken + offset).replace(tzinfo=zone(tz_name)).astimezone(timezone.utc)


def utc_label(tz_name: str, when: datetime | None = None) -> str:
    """'UTC+02:00' for a zone (now, or at `when`): a hint beside the name."""
    when = when or datetime.now(timezone.utc)
    off = when.astimezone(zone(tz_name)).utcoffset() or timedelta(0)
    minutes = int(off.total_seconds() // 60)
    sign = "-" if minutes < 0 else "+"
    return f"UTC{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def local_text(utc: datetime, tz_name: str, full: bool = True) -> str:
    """A UTC time as the camera's clock showed it (for the tool tips of the track list: 'LT')."""
    return utc.astimezone(zone(tz_name)).strftime(SHOWN if full else "%H:%M:%S")


def utc_text(utc: datetime, full: bool = True) -> str:
    return utc.astimezone(timezone.utc).strftime(SHOWN if full else "%H:%M:%S")
