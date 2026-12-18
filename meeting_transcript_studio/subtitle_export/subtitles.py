"""Render timestamped transcript segments as SRT or WebVTT subtitles."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping


def _timestamp_milliseconds(seconds: object, label: str) -> int:
    try:
        if isinstance(seconds, bool):
            raise TypeError
        value = float(seconds)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"字幕片段缺少有效的{label}时间戳") from error
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"字幕片段缺少有效的{label}时间戳")
    try:
        return round(value * 1000)
    except (OverflowError, ValueError) as error:
        raise ValueError(f"字幕片段缺少有效的{label}时间戳") from error


def _timestamp(milliseconds: int, separator: str) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02}{separator}{milliseconds:03}"


def _caption_text(segment: Mapping[str, object]) -> str:
    speaker = str(segment.get("speaker") or "").strip()
    text = str(segment.get("text") or "").strip()
    return f"{speaker}：{text}" if speaker else text


def render_subtitles(
    segments: Iterable[Mapping[str, object]], format_name: str
) -> str:
    """将已保存的转写片段渲染为 SRT 或 WebVTT。"""
    if format_name not in {"srt", "vtt"}:
        raise ValueError("字幕格式仅支持 SRT 或 VTT")

    webvtt = format_name == "vtt"
    lines = ["WEBVTT", ""] if webvtt else []
    for index, segment in enumerate(segments, start=1):
        if not isinstance(segment, Mapping):
            raise TypeError("字幕片段格式无效")
        if not str(segment.get("text") or "").strip():
            raise ValueError("字幕片段正文不能为空")

        separator = "." if webvtt else ","
        start_milliseconds = _timestamp_milliseconds(segment.get("start"), "开始")
        end_milliseconds = _timestamp_milliseconds(segment.get("end"), "结束")
        if end_milliseconds <= start_milliseconds:
            raise ValueError("字幕片段的结束时间必须晚于开始时间")
        start = _timestamp(start_milliseconds, separator)
        end = _timestamp(end_milliseconds, separator)
        if not webvtt:
            lines.append(str(index))
        lines.extend((f"{start} --> {end}", _caption_text(segment), ""))

    if not lines or (webvtt and len(lines) == 2):
        raise ValueError("没有可导出的字幕片段")

    return "\n".join(lines).rstrip() + "\n"
