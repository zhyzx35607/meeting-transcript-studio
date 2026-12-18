"""将转写片段导出为常见的字幕和文档格式。"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from html import escape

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


def _markdown(
    segments: Iterable[Mapping[str, object]], meeting_name: str = "会议转写"
) -> str:
    title = " ".join(meeting_name.split()) or "会议转写"
    lines = [f"# {title}", ""]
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
    segment_list = list(segments)
    if not segment_list:
        return "WEBVTT\n" if webvtt else "\n"
    return render_subtitles(segment_list, "vtt" if webvtt else "srt")


def _html_text(value: object) -> str:
    escaped = escape(str(value), quote=True)
    return re.sub(
        r"(?i)(?<![a-z0-9+.-])([a-z][a-z0-9+.-]*):",
        lambda match: f"{match.group(1)}&#58;",
        escaped,
    )


def _html_timestamp(value: object) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return _timestamp(0, ".")
    try:
        seconds = float(value)
    except OverflowError:
        return _timestamp(0, ".")
    if not math.isfinite(seconds):
        return _timestamp(0, ".")
    return _timestamp(seconds, ".")


def _html_list_section(
    title: str,
    entries: Iterable[tuple[str, str]],
) -> str:
    rows = [
        f'<li><time>{_html_text(timestamp)}</time> {_html_text(label)}</li>'
        for timestamp, label in entries
    ]
    if not rows:
        return ""
    return (
        f'<section class="metadata-section"><h2>{_html_text(title)}</h2>'
        f'<ul>{"".join(rows)}</ul></section>'
    )


def render_offline_html(
    record_or_segments: Mapping[str, object] | Iterable[Mapping[str, object]],
) -> str:
    """Render a complete, self-contained HTML transcript for offline reading.

    A record mapping may contain meeting metadata and chapters. Passing only segments
    remains useful to callers that use the simple ``render_export`` interface.
    """
    if isinstance(record_or_segments, Mapping):
        record = record_or_segments
        raw_segments = record.get("segments", [])
    else:
        record = {}
        raw_segments = record_or_segments

    segments = [
        segment for segment in raw_segments
        if isinstance(segment, Mapping)
    ] if isinstance(raw_segments, Iterable) and not isinstance(raw_segments, (str, bytes)) else []
    meeting_name = record.get("meeting_name", "未命名会议")
    if not isinstance(meeting_name, str) or not meeting_name.strip():
        meeting_name = "未命名会议"
    meeting_date = record.get("meeting_date")
    if not isinstance(meeting_date, str):
        meeting_date = ""
    summary = record.get("minutes_summary")
    if not isinstance(summary, str):
        summary = ""

    transcript_rows: list[str] = []
    encountered_speakers: list[str] = []
    for segment in segments:
        start = _html_timestamp(segment.get("start", 0))
        end = _html_timestamp(segment.get("end", 0))
        speaker_value = segment.get("speaker")
        speaker = speaker_value.strip() if isinstance(speaker_value, str) else ""
        text_value = segment.get("text")
        text = text_value if isinstance(text_value, str) else ""
        if speaker and speaker not in encountered_speakers:
            encountered_speakers.append(speaker)
        speaker_markup = (
            f'<span class="speaker">{_html_text(speaker)}</span>'
            if speaker
            else '<span class="speaker unlabelled">未标注</span>'
        )
        transcript_rows.append(
            '<li class="transcript-entry">'
            f'<div class="entry-meta"><time>{_html_text(start)}</time>'
            f'<span aria-hidden="true">–</span><time>{_html_text(end)}</time>'
            f'{speaker_markup}</div>'
            f'<p>{_html_text(text)}</p></li>'
        )

    saved_speakers = record.get("speakers")
    speakers = list(encountered_speakers)
    if isinstance(saved_speakers, Iterable) and not isinstance(saved_speakers, (str, bytes)):
        for speaker in saved_speakers:
            if isinstance(speaker, str) and speaker.strip() and speaker.strip() not in speakers:
                speakers.append(speaker.strip())

    speaker_section = ""
    if speakers:
        speaker_items = "".join(f"<li>{_html_text(speaker)}</li>" for speaker in speakers)
        speaker_section = (
            '<section class="metadata-section"><h2>发言人</h2>'
            f'<ul class="speaker-list">{speaker_items}</ul></section>'
        )

    marker_entries: list[tuple[str, str]] = []
    markers = record.get("chapter_markers")
    if isinstance(markers, Iterable) and not isinstance(markers, (str, bytes)):
        for marker in markers:
            if isinstance(marker, Mapping) and isinstance(marker.get("title"), str):
                marker_entries.append(
                    (_html_timestamp(marker.get("time")), marker["title"])
                )
    marker_section = _html_list_section("会议章节", marker_entries)

    topic_entries: list[tuple[str, str]] = []
    topics = record.get("topic_chapters")
    if isinstance(topics, Iterable) and not isinstance(topics, (str, bytes)):
        for chapter in topics:
            if isinstance(chapter, Mapping) and isinstance(chapter.get("title"), str):
                period = (
                    f'{_html_timestamp(chapter.get("start"))}–'
                    f'{_html_timestamp(chapter.get("end"))}'
                )
                topic_entries.append((period, chapter["title"]))
    topic_section = _html_list_section("议题章节", topic_entries)

    date_markup = f'<p class="meeting-date">{_html_text(meeting_date)}</p>' if meeting_date else ""
    summary_markup = (
        '<section class="summary"><h2>会议摘要</h2>'
        f'<p>{_html_text(summary)}</p></section>'
        if summary.strip()
        else ""
    )
    transcript_markup = (
        f'<ol class="transcript">{"".join(transcript_rows)}</ol>'
        if transcript_rows
        else '<p class="empty">暂无转写片段。</p>'
    )
    document_title = _html_text(meeting_name)
    return (
        '<!doctype html>\n'
        '<html lang="zh-CN">\n'
        '<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta http-equiv="Content-Security-Policy" '
        'content="default-src &#x27;none&#x27;; style-src &#x27;unsafe-inline&#x27;; '
        'base-uri &#x27;none&#x27;; form-action &#x27;none&#x27;">\n'
        f'<title>{document_title}</title>\n'
        '<style>\n'
        ':root{color-scheme:light;--ink:#20272e;--muted:#65717d;--line:#dce2e8;'
        '--paper:#fff;--accent:#315c80}\n'
        '*{box-sizing:border-box}\n'
        'body{margin:0;background:#f3f5f7;color:var(--ink);font:16px/1.65 system-ui,'
        '-apple-system,"Segoe UI",sans-serif}\n'
        'main{max-width:900px;margin:32px auto;padding:44px 56px;background:var(--paper);'
        'box-shadow:0 8px 32px #17212b12}\n'
        'header{border-bottom:1px solid var(--line);padding-bottom:22px;margin-bottom:28px}\n'
        'h1{font-size:2rem;line-height:1.25;margin:0;overflow-wrap:anywhere}\n'
        'h2{font-size:1.2rem;margin:0 0 12px}\n'
        '.meeting-date,.entry-meta,.empty{color:var(--muted)}\n'
        '.meeting-date{margin:10px 0 0}\n'
        '.summary,.metadata-section{margin:26px 0;padding:18px 22px;background:#f7f9fb;'
        'border-radius:10px;break-inside:avoid}\n'
        '.summary p{white-space:pre-wrap;margin:0}\n'
        '.metadata-section ul{margin:0;padding-left:24px}\n'
        '.metadata-section li{padding:3px 0}\n'
        '.metadata-section time{font-variant-numeric:tabular-nums;color:var(--muted);'
        'margin-right:8px}\n'
        '.transcript{padding:0;margin:0;list-style:none;counter-reset:entry}\n'
        '.transcript-entry{padding:18px 0;border-bottom:1px solid var(--line);'
        'break-inside:avoid}\n'
        '.entry-meta{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:.9rem;'
        'font-variant-numeric:tabular-nums}\n'
        '.speaker{color:var(--accent);font-weight:650;margin-left:8px}\n'
        '.unlabelled{color:var(--muted);font-weight:400}\n'
        '.transcript-entry p{white-space:pre-wrap;overflow-wrap:anywhere;margin:7px 0 0}\n'
        'footer{margin-top:30px;color:var(--muted);font-size:.85rem}\n'
        '@media(max-width:640px){main{margin:0;padding:28px 20px;box-shadow:none}h1{font-size:1.6rem}}\n'
        '@media print{body{background:#fff;font-size:11pt}main{max-width:none;margin:0;padding:0;'
        'box-shadow:none}.summary,.metadata-section{background:#fff;border:1px solid var(--line);'
        'padding:12px 16px}a{color:inherit}}\n'
        '</style>\n'
        '</head>\n'
        '<body>\n'
        '<main>\n'
        f'<header><h1>{document_title}</h1>{date_markup}</header>\n'
        f'{summary_markup}\n'
        f'{marker_section}\n'
        f'{topic_section}\n'
        f'{speaker_section}\n'
        '<section aria-labelledby="transcript-title">'
        '<h2 id="transcript-title">会议转写</h2>'
        f'{transcript_markup}</section>\n'
        '<footer>离线会议记录</footer>\n'
        '</main>\n'
        '</body>\n'
        '</html>\n'
    )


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


def render_export(
    segments: Mapping[str, object] | Iterable[Mapping[str, object]], format_name: str
) -> str:
    """返回指定格式的 UTF-8 文本内容。"""
    if format_name == "html":
        return render_offline_html(segments)
    meeting_name = None
    if isinstance(segments, Mapping):
        meeting_name = segments.get("meeting_name")
        segments = segments.get("segments", [])
    segment_list = list(segments)
    if format_name == "markdown":
        return _markdown(
            segment_list,
            meeting_name.strip() if isinstance(meeting_name, str) and meeting_name.strip() else "会议转写",
        )
    if format_name == "txt":
        return _text(segment_list)
    if format_name == "srt":
        return _subtitles(segment_list, webvtt=False)
    if format_name == "vtt":
        return _subtitles(segment_list, webvtt=True)
    if format_name == "json":
        return json.dumps(segment_list, ensure_ascii=False, indent=2) + "\n"
    raise ValueError(f"不支持的导出格式：{format_name}")
