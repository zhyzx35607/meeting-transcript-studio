"""Parse SRT and WebVTT files into the saved transcript segment structure."""

from __future__ import annotations

import html
import math
import re

_TIMESTAMP = re.compile(
    r"(?:(?P<hours>[0-9]{2,}):)?(?P<minutes>[0-9]{2}):(?P<seconds>[0-9]{2})"
    r"(?P<separator>[,.])(?P<milliseconds>[0-9]{3})\Z"
)
_TIMING_LINE = re.compile(
    r"(?P<start>\S+?)[ \t]*-->[ \t]*(?P<end>\S+)(?:[ \t]+(?P<settings>.*))?\Z"
)
_CUE_SETTINGS = re.compile(r"[^ \t:]+:[^ \t]+(?:[ \t]+[^ \t:]+:[^ \t]+)*\Z")
_VOICE = re.compile(r"<v(?:\.[^\s<>]+)*[ \t]+([^<>]+)>", re.IGNORECASE)
_LINE_BREAK = re.compile(r"<br[ \t]*/?>", re.IGNORECASE)
_FORMATTING_TAG = re.compile(
    r"</?(?:b|i|u|s|c|v|lang|ruby|rt|font|span)(?:\.[^\s<>]+)*"
    r"(?:[ \t]+[^<>]*)?[ \t]*>"
    r"|<(?:[0-9]{2,}:)?[0-9]{2}:[0-9]{2}\.[0-9]{3}>",
    re.IGNORECASE,
)
_SPEAKER_PREFIX = re.compile(r"([^\n:：]+)[:：][ \t]*([\s\S]*)\Z")


def _blocks(content: str) -> list[tuple[int, list[str]]]:
    blocks: list[tuple[int, list[str]]] = []
    lines: list[str] = []
    first_line = 1
    for line_number, line in enumerate(content.split("\n"), start=1):
        if line.strip():
            if not lines:
                first_line = line_number
            lines.append(line)
        elif lines:
            blocks.append((first_line, lines))
            lines = []
    if lines:
        blocks.append((first_line, lines))
    return blocks


def _timestamp(value: str, format_name: str, line_number: int) -> float:
    match = _TIMESTAMP.fullmatch(value)
    if match is None:
        raise ValueError(f"字幕第 {line_number} 行的时间戳格式无效")
    if format_name == "srt" and match["hours"] is None:
        raise ValueError(f"字幕第 {line_number} 行的 SRT 时间戳缺少小时")
    if format_name == "vtt" and match["separator"] != ".":
        raise ValueError(f"字幕第 {line_number} 行的 VTT 时间戳应使用小数点")
    minutes, seconds = int(match["minutes"]), int(match["seconds"])
    if minutes > 59 or seconds > 59:
        raise ValueError(f"字幕第 {line_number} 行的时间戳超出有效范围")
    result = (
        float(match["hours"] or "0") * 3600
        + minutes * 60
        + seconds
        + int(match["milliseconds"]) / 1000
    )
    if not math.isfinite(result):
        raise ValueError(f"字幕第 {line_number} 行的时间戳超出有效范围")
    return result


def _caption(lines: list[str]) -> tuple[str, str | None]:
    source = "\n".join(lines).strip()
    voices = {html.unescape(match[1]).strip() for match in _VOICE.finditer(source)}
    voices.discard("")
    speaker = next(iter(voices)) if len(voices) == 1 else None
    if len(voices) > 1:
        # A segment has one speaker field. Keep every voice in the caption when
        # a WebVTT cue contains several speakers sharing the same time range.
        source = _VOICE.sub(lambda match: f"{html.unescape(match[1]).strip()}：", source)
    text = html.unescape(_FORMATTING_TAG.sub("", _LINE_BREAK.sub("\n", source))).strip()
    if speaker is None and len(voices) < 2:
        prefix = _SPEAKER_PREFIX.fullmatch(text)
        if prefix is not None and not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*://", text):
            speaker = prefix[1].strip() or None
            text = prefix[2].strip()
    return text, speaker


def parse_subtitles(content: str | bytes, format_name: str) -> list[dict[str, float | str | None]]:
    """Read UTF-8 subtitles, preserving cue order, time ranges and multiline text.

    Overlapping cues are retained. Invalid or empty cues reject the whole file
    so that callers can validate an upload before changing the saved meeting.
    """
    if not isinstance(format_name, str) or format_name.lower().lstrip(".") not in {"srt", "vtt"}:
        raise ValueError("字幕格式仅支持 SRT 或 VTT")
    format_name = format_name.lower().lstrip(".")
    if isinstance(content, bytes):
        try:
            content = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("字幕文件必须使用 UTF-8 编码") from error
    if not isinstance(content, str):
        raise TypeError("字幕内容必须是 UTF-8 文字")
    content = content.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = _blocks(content)
    if not blocks:
        raise ValueError("字幕文件为空")
    if "\x00" in content:
        raise ValueError("字幕文件包含无效字符，请使用 UTF-8 编码")
    webvtt = format_name == "vtt"
    if webvtt:
        header = blocks.pop(0)[1]
        if (
            not re.fullmatch(r"WEBVTT(?:[ \t].*)?", header[0].strip())
            or any("-->" in line for line in header)
        ):
            raise ValueError("VTT 文件缺少有效的 WEBVTT 文件头或文件头后的空行")

    segments: list[dict[str, float | str | None]] = []
    for line_number, lines in blocks:
        first_line = lines[0].strip()
        if webvtt and (
            first_line in {"NOTE", "STYLE", "REGION"}
            or first_line.startswith(("NOTE ", "NOTE\t"))
        ):
            continue
        timing_index = 0 if "-->" in first_line else 1
        if timing_index and (len(lines) < 2 or (not webvtt and not first_line.isascii())):
            raise ValueError(f"字幕第 {line_number} 行缺少有效的时间范围")
        if not webvtt and timing_index and not first_line.isdigit():
            raise ValueError(f"字幕第 {line_number} 行的 SRT 序号无效")
        timing_line_number = line_number + timing_index
        timing = _TIMING_LINE.fullmatch(lines[timing_index].strip())
        if timing is None:
            raise ValueError(f"字幕第 {timing_line_number} 行的时间范围格式无效")
        settings = timing["settings"]
        if settings and (not webvtt or _CUE_SETTINGS.fullmatch(settings) is None):
            raise ValueError(f"字幕第 {timing_line_number} 行的时间范围格式无效")
        start = _timestamp(timing["start"], format_name, timing_line_number)
        end = _timestamp(timing["end"], format_name, timing_line_number)
        if end <= start:
            raise ValueError(f"字幕第 {timing_line_number} 行的结束时间必须晚于开始时间")
        text, speaker = _caption(lines[timing_index + 1 :])
        if not text:
            raise ValueError(f"字幕第 {timing_line_number} 行对应的正文为空")
        segments.append({"start": start, "end": end, "text": text, "speaker": speaker})

    if not segments:
        raise ValueError("字幕文件中没有可导入的字幕片段")
    return segments
