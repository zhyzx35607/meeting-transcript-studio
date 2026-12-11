"""Render timestamped transcript segments as SRT or WebVTT subtitles."""

from __future__ import annotations

from collections.abc import Iterable, Mapping


def _timestamp(seconds: object, separator: str) -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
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
        separator = "." if webvtt else ","
        start = _timestamp(segment.get("start", 0), separator)
        end = _timestamp(segment.get("end", 0), separator)
        if not webvtt:
            lines.append(str(index))
        lines.extend((f"{start} --> {end}", _caption_text(segment), ""))

    return "\n".join(lines).rstrip() + "\n"
