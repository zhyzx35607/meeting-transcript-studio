"""将转写片段导出为常见的字幕和文档格式。"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping

from .subtitle_export import render_subtitles


def _timestamp(seconds: float, separator: str = ",") -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02}{separator}{milliseconds:03}"


def _segment_line(segment: Mapping[str, object]) -> str:
    speaker = str(segment.get("speaker") or "").strip()
    text = str(segment.get("text") or "").strip()
    return f"{speaker}：{text}" if speaker else text


def _document_line(segment: Mapping[str, object]) -> str:
    speaker = str(segment.get("speaker") or "").strip() or "未标注"
    text = str(segment.get("text") or "").strip()
    return f"{speaker}：{text}"


def _markdown(segments: Iterable[Mapping[str, object]]) -> str:
    lines = ["# 会议转写", ""]
    for segment in segments:
        start = _timestamp(float(segment.get("start", 0)), ":")
        end = _timestamp(float(segment.get("end", 0)), ":")
        lines.append(f"**{start}–{end}** {_document_line(segment)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_speaker_markdown(
    segments: Iterable[Mapping[str, object]], speaker: str
) -> str:
    """按发言人生成带标题和时间戳的 Markdown 摘要。"""
    lines = [f"# 发言人摘要：{speaker.strip()}", ""]
    for segment in segments:
        start = _timestamp(float(segment.get("start", 0)), ":")
        end = _timestamp(float(segment.get("end", 0)), ":")
        lines.append(f"**{start}–{end}** {_document_line(segment)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _text(segments: Iterable[Mapping[str, object]]) -> str:
    lines = []
    for segment in segments:
        start = _timestamp(float(segment.get("start", 0)), ":")
        end = _timestamp(float(segment.get("end", 0)), ":")
        lines.append(f"[{start}–{end}] {_document_line(segment)}")
    return "\n".join(lines) + ("\n" if lines else "")


def _subtitles(segments: Iterable[Mapping[str, object]], *, webvtt: bool) -> str:
    return render_subtitles(segments, "vtt" if webvtt else "srt")


def render_bilingual_subtitles(
    segments: Iterable[Mapping[str, object]], format_name: str = "srt"
) -> str:
    """按原片段时间轴生成原文在前、译文在后的双语字幕。"""
    if format_name not in {"srt", "vtt"}:
        raise ValueError("双语字幕仅支持 SRT 或 VTT")
    translated_segments = []
    for segment in segments:
        translation = segment.get("translation")
        if not isinstance(translation, str) or not translation.strip():
            continue
        translated_segments.append(
            {
                **segment,
                "text": f"{_segment_line(segment)}\n{translation.strip()}",
                "speaker": None,
            }
        )
    if not translated_segments:
        raise ValueError("没有可导出的双语片段")
    return _subtitles(translated_segments, webvtt=format_name == "vtt")


def render_export(segments: Iterable[Mapping[str, object]], format_name: str) -> str:
    """返回指定格式的 UTF-8 文本内容。"""
    segment_list = list(segments)
    if format_name == "markdown":
        return _markdown(segment_list)
    if format_name == "txt":
        return _text(segment_list)
    if format_name == "srt":
        return _subtitles(segment_list, webvtt=False)
    if format_name == "vtt":
        return _subtitles(segment_list, webvtt=True)
    if format_name == "json":
        return json.dumps(segment_list, ensure_ascii=False, indent=2) + "\n"
    raise ValueError(f"不支持的导出格式：{format_name}")
