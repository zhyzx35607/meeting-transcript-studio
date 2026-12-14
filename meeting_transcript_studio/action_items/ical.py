"""将有截止日期的行动项导出为 RFC 5545 日历文本。"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any


def export_ics(items: list[dict[str, Any]], meeting_title: str) -> str:
    """导出有合法截止日期的行动项为 all-day VEVENT。"""
    if not isinstance(items, list):
        raise TypeError("行动项必须是列表")
    if not isinstance(meeting_title, str):
        raise TypeError("会议名称必须是文字")

    title = meeting_title.strip() or "未命名会议"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Meeting Transcript Studio//Action Items//ZH",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        due = _valid_due_date(item.get("due_date"))
        if due is None:
            continue

        task_title = _text(item.get("text")) or "未命名行动项"
        assignee = _text(item.get("assignee")) or "未分配"
        source_text = _text(item.get("source_text"))
        event_identity = _text(item.get("id")) or f"index:{index}"
        uid_seed = f"{title}\0{event_identity}"
        uid = f"{uuid.uuid5(uuid.NAMESPACE_URL, uid_seed)}@meeting-transcript-studio.local"

        description = [
            f"负责人：{assignee}",
            f"截止日期：{due.isoformat()}",
            f"来源会议：{title}",
        ]
        if source_text:
            description.append(f"转写原文：{source_text}")

        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{timestamp}",
                f"DTSTART;VALUE=DATE:{due:%Y%m%d}",
            ]
        )
        # RFC 5545 uses an exclusive DTEND. The DATE DTSTART alone defaults to
        # a one-day event when the deadline is the last representable date.
        if due < date.max:
            lines.append(f"DTEND;VALUE=DATE:{date.fromordinal(due.toordinal() + 1):%Y%m%d}")
        lines.extend(
            [
                f"SUMMARY:{_escape_text(task_title)}",
                f"DESCRIPTION:{_escape_text(chr(10).join(description))}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_line(line) for line in lines) + "\r\n"


def _valid_due_date(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    if parsed.isoformat() != value:
        return None
    return parsed


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _escape_text(value: str) -> str:
    """Escape RFC 5545 TEXT delimiters and embedded line breaks."""
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    return (
        normalized.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _fold_line(line: str) -> str:
    """Fold at UTF-8 character boundaries to at most 75 octets per line."""
    physical_lines: list[str] = []
    current = bytearray()
    for character in line:
        encoded = character.encode("utf-8")
        if current and len(current) + len(encoded) > 75:
            physical_lines.append(current.decode("utf-8"))
            current = bytearray(b" ")
        current.extend(encoded)
    physical_lines.append(current.decode("utf-8"))
    return "\r\n".join(physical_lines)
