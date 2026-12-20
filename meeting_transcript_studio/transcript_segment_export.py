"""Render selected transcript segments as Markdown or CSV."""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Iterable, Mapping


def _timestamp(value: object) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError(f"无效的片段时间戳：{value!r}")
    try:
        seconds = float(value)
    except OverflowError as error:
        raise ValueError(f"无效的片段时间戳：{value!r}") from error
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError(f"无效的片段时间戳：{value!r}")
    try:
        milliseconds = round(seconds * 1000)
    except OverflowError as error:
        raise ValueError(f"无效的片段时间戳：{value!r}") from error
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02}:{milliseconds:03}"


def _segment_values(segment: Mapping[str, object]) -> tuple[str, str, str, str]:
    start = _timestamp(segment.get("start", 0))
    end = _timestamp(segment.get("end", 0))
    speaker_value = segment.get("speaker")
    speaker = str(speaker_value).strip() if speaker_value is not None else ""
    text_value = segment.get("text", "")
    if not isinstance(text_value, str):
        raise TypeError("片段原文必须是文本")
    return start, end, speaker or "未标注", text_value


def render_selected_segments(
    segments: Iterable[Mapping[str, object]],
    segment_indices: Iterable[int],
    format_name: str,
) -> str:
    """Render selected segment indexes in source order as Markdown or CSV."""
    if not isinstance(format_name, str) or format_name not in {"markdown", "md", "csv"}:
        raise ValueError(f"不支持的选中片段导出格式：{format_name}")

    segment_list = list(segments)
    try:
        requested_indices = list(segment_indices)
    except TypeError as error:
        raise ValueError("片段索引必须是整数序列") from error

    selected_indices: set[int] = set()
    for index in requested_indices:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(segment_list):
            raise ValueError(f"片段索引无效：{index!r}")
        selected_indices.add(index)

    rows = [
        _segment_values(segment_list[index])
        for index in range(len(segment_list))
        if index in selected_indices
    ]

    if format_name in {"markdown", "md"}:
        if not rows:
            return "# 选中片段\n"
        rendered_rows = [
            f"**{start}–{end}** {speaker}：{text}"
            for start, end, speaker, text in rows
        ]
        return "# 选中片段\n\n" + "\n\n".join(rendered_rows) + "\n"

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("start", "end", "speaker", "text"))
    writer.writerows(rows)
    return output.getvalue()
