"""Render a saved meeting as a timed RFC 5545 calendar event."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from icalendar import Calendar, Event, Timezone


_MEETING_TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")


def export_meeting_calendar(record: dict[str, Any], source_url: str) -> bytes:
    """Build a calendar file when the saved meeting contains explicit timing."""
    meeting_date = _meeting_date(record.get("meeting_date"))
    start_time = _meeting_start_time(record.get("meeting_start_time"))
    duration = _meeting_duration(record.get("meeting_duration_minutes"))
    timezone_name = _meeting_timezone(record.get("meeting_timezone"))

    try:
        zone = ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValueError("请填写有效的 IANA 时区，例如 Asia/Shanghai") from error

    start_value = datetime.combine(meeting_date, start_time)
    start = start_value.replace(tzinfo=zone)
    if start.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != start_value:
        raise ValueError("会议开始时间在所选时区中不存在，请调整时间或时区")
    end = (start.astimezone(timezone.utc) + timedelta(minutes=duration)).astimezone(zone)

    first_date = date(max(1, start.year - 1), 1, 1)
    last_date = date(min(9999, end.year + 2), 1, 1) if end.year < 9998 else date.max
    timezone_component = Timezone.from_tzinfo(
        zone,
        first_date=first_date,
        last_date=last_date,
    )

    title = record.get("meeting_name")
    if not isinstance(title, str) or not title.strip():
        title = "未命名会议"
    summary = record.get("minutes_summary")
    if not isinstance(summary, str):
        summary = ""

    calendar = Calendar()
    calendar.add("prodid", "-//Meeting Transcript Studio//Meeting Calendar//ZH")
    calendar.add("version", "2.0")
    calendar.add("calscale", "GREGORIAN")
    calendar.add_component(timezone_component)

    event = Event()
    event.add("uid", f"{uuid.uuid4()}@meeting-transcript-studio.local")
    event.add("dtstamp", datetime.now(timezone.utc))
    event.add("dtstart", start)
    event.add("dtend", end)
    event.add("summary", title.strip())
    event.add("description", summary.strip())
    event.add("url", source_url)
    calendar.add_component(event)
    return calendar.to_ical()


def _meeting_date(value: object) -> date:
    if not isinstance(value, str):
        raise ValueError("请先填写会议日期后再下载日历")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("会议日期格式应为 YYYY-MM-DD") from error
    if parsed.isoformat() != value:
        raise ValueError("会议日期格式应为 YYYY-MM-DD")
    return parsed


def _meeting_start_time(value: object) -> datetime.time:
    if not isinstance(value, str) or not _MEETING_TIME_PATTERN.fullmatch(value):
        raise ValueError("请填写会议开始时间，格式为 HH:MM")
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError as error:
        raise ValueError("会议开始时间无效，请使用 00:00 至 23:59") from error


def _meeting_duration(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("请填写大于 0 的会议时长（分钟）")
    return value


def _meeting_timezone(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请填写会议时区，例如 Asia/Shanghai")
    return value.strip()
