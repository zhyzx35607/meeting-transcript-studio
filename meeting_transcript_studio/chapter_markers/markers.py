"""人工维护的会议章节标记。"""

from __future__ import annotations

import math
import uuid
from collections.abc import Mapping, Sequence
from typing import Any


def validate_markers(value: object, duration: float | None = None) -> list[dict[str, Any]]:
    """验证并规范化章节标记，按真实音频时间排序。

    标记代表一个跳转时点，不含片段结束时间；稳定 ID 让页面重排后仍可定位同一章节。
    """
    if not isinstance(value, list):
        raise TypeError("会议章节必须是列表")
    audio_duration = _number(duration, "录音时长") if duration is not None else None
    markers: list[dict[str, Any]] = []
    ids: set[str] = set()
    for marker in value:
        if not isinstance(marker, Mapping):
            raise TypeError("会议章节格式无效")
        marker_id = marker.get("id")
        title = marker.get("title")
        timestamp = _number(marker.get("time"), "章节时间")
        if not isinstance(marker_id, str) or not marker_id.strip():
            raise ValueError("章节标识无效")
        marker_id = marker_id.strip()
        if marker_id in ids:
            raise ValueError("章节标识不能重复")
        ids.add(marker_id)
        if not isinstance(title, str) or not title.strip():
            raise ValueError("章节标题不能为空")
        if "\n" in title or "\r" in title:
            raise ValueError("章节标题不能包含换行")
        if timestamp < 0:
            raise ValueError("章节时间不能小于零")
        if audio_duration is not None and timestamp > audio_duration:
            raise ValueError("章节时间超出录音长度")
        markers.append({"id": marker_id, "title": title.strip(), "time": timestamp})
    return sorted(markers, key=lambda item: item["time"])


def add_marker(
    markers: Sequence[Mapping[str, Any]],
    title: str,
    timestamp: float,
    *,
    duration: float | None = None,
) -> list[dict[str, Any]]:
    """新增章节并返回按时间排序的新列表。"""
    current = validate_markers(list(markers), duration)
    marker = {"id": uuid.uuid4().hex, "title": title, "time": timestamp}
    return validate_markers([*current, marker], duration)


def update_marker(
    markers: Sequence[Mapping[str, Any]],
    marker_id: str,
    *,
    title: str | None = None,
    timestamp: float | None = None,
    duration: float | None = None,
) -> list[dict[str, Any]]:
    """重命名章节或调整时间；未提供的字段保持不变。"""
    current = validate_markers(list(markers), duration)
    if title is None and timestamp is None:
        raise ValueError("请提供要修改的标题或时间")
    found = False
    updated: list[dict[str, Any]] = []
    for marker in current:
        if marker["id"] == marker_id:
            found = True
            updated.append({
                "id": marker["id"],
                "title": marker["title"] if title is None else title,
                "time": marker["time"] if timestamp is None else timestamp,
            })
        else:
            updated.append(marker)
    if not found:
        raise ValueError("找不到要修改的章节")
    return validate_markers(updated, duration)


def delete_marker(
    markers: Sequence[Mapping[str, Any]], marker_id: str
) -> list[dict[str, Any]]:
    """删除指定章节；目标不存在时明确报错。"""
    current = validate_markers(list(markers))
    updated = [marker for marker in current if marker["id"] != marker_id]
    if len(updated) == len(current):
        raise ValueError("找不到要删除的章节")
    return updated


def render_markdown(markers: Sequence[Mapping[str, Any]], duration: float | None = None) -> str:
    """导出适合粘贴到会议记录的中文时间目录。"""
    rows = validate_markers(list(markers), duration)
    lines = ["# 会议章节目录", ""]
    lines.extend(f"- {format_timestamp(marker['time'])} {marker['title']}" for marker in rows)
    return "\n".join(lines) + "\n"


def format_timestamp(timestamp: float) -> str:
    """将音频秒数格式化为 HH:MM:SS。"""
    seconds = _number(timestamp, "章节时间")
    if seconds < 0:
        raise ValueError("章节时间不能小于零")
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, seconds_part = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d}"


def _number(value: object, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError(f"{label}无效")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{label}无效") from error
    if not math.isfinite(number):
        raise ValueError(f"{label}无效")
    return number
