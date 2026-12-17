"""Render a plain-text follow-up email from saved meeting notes and action items."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def render_follow_up_draft(
    record: dict[str, Any], items: list[dict[str, Any]]
) -> str:
    """Build an editable follow-up email without inferring missing meeting details."""
    meeting_name = _text(record.get("meeting_name"), "未命名会议")
    meeting_date = _text(record.get("meeting_date"), "未记录")
    summary = _text(record.get("minutes_summary"), "")
    if not summary:
        summary = "[请在此补充会议结论；尚未保存会议纪要摘要。]"

    lines = [
        f"主题：{meeting_name} 会后跟进",
        f"会议：{meeting_name}",
        f"日期：{meeting_date}",
        "",
        "大家好：",
        "",
        "会议结论：",
        summary,
        "",
        "行动事项：",
    ]

    if items:
        for item in items:
            task = _text(item.get("text"), "[行动事项内容不可用]")
            details: list[str] = []
            assignee = _text(item.get("assignee"), "")
            due_date = _text(item.get("due_date"), "")
            status = _text(item.get("status"), "")
            if assignee:
                details.append(f"负责人：{assignee}")
            if due_date:
                details.append(f"截止日期：{due_date}")
            if status:
                status_label = {"open": "未完成", "done": "已完成"}.get(status, status)
                details.append(f"状态：{status_label}")
            suffix = f"（{'；'.join(details)}）" if details else ""
            lines.append(f"- {task}{suffix}")

            timestamp = _transcript_timestamp(item.get("start"))
            speaker = _text(item.get("speaker"), "未记录")
            lines.append(
                f"  转录来源：时间戳：{timestamp}（来自转录）；发言人：{speaker}。"
            )
    else:
        lines.append("- 暂无已保存的行动事项。")

    lines.extend(["", "此致，", "[你的姓名]"])
    return "\n".join(lines)


def _text(value: Any, fallback: str) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else fallback


def _transcript_timestamp(value: Any) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "未记录"
    try:
        total_seconds = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return "未记录"
    if not total_seconds.is_finite() or total_seconds < 0:
        return "未记录"

    hours = int(total_seconds // 3600)
    remaining_seconds = total_seconds - (hours * 3600)
    minutes = int(remaining_seconds // 60)
    seconds = remaining_seconds - (minutes * 60)
    whole_seconds = int(seconds)
    fractional_seconds = seconds - whole_seconds
    seconds_text = f"{whole_seconds:02d}"
    if fractional_seconds:
        fraction_digits = format(fractional_seconds, "f").split(".", 1)[1].rstrip("0")
        seconds_text = f"{seconds_text}.{fraction_digits}"

    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds_text}"
    return f"{minutes:02d}:{seconds_text}"
