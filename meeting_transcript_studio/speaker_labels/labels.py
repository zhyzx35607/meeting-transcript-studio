"""对带时间戳的转写片段执行发言人查询和汇总。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any


def _speaker_name(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def list_speakers(
    segments: Iterable[Mapping[str, Any]], speakers: Iterable[str] = ()
) -> list[str]:
    """清理姓名并补入片段中已有的姓名，保持首次出现顺序。"""
    names: list[str] = []
    seen: set[str] = set()
    for value in (*speakers, *(_speaker_name(segment.get("speaker")) for segment in segments)):
        name = _speaker_name(value)
        if name and name not in seen:
            names.append(name)
            seen.add(name)
    return names


def filter_segments(
    segments: Sequence[dict[str, Any]], speaker: str | None = None
) -> list[dict[str, Any]]:
    """按姓名筛选片段；speaker 为 None 时返回全部，空字符串表示未标注。"""
    if speaker is None:
        return list(segments)
    target = _speaker_name(speaker)
    if not target:
        return [segment for segment in segments if not _speaker_name(segment.get("speaker"))]
    return [
        segment
        for segment in segments
        if _speaker_name(segment.get("speaker")) == target
    ]


def summarize_speakers(
    segments: Iterable[Mapping[str, Any]], speakers: Iterable[str] = ()
) -> list[dict[str, str | int | float | None]]:
    """按片段起止时间汇总每位发言人的片段数和发言秒数。

    未标注片段作为 speaker 为 None 的一行汇总，便于界面显示未标注数量和时长。
    """
    segment_list = list(segments)
    rows: dict[str | None, dict[str, str | int | float | None]] = {}
    for name in list_speakers(segment_list, speakers):
        rows[name] = {"speaker": name, "count": 0, "duration_seconds": 0.0}

    for segment in segment_list:
        name = _speaker_name(segment.get("speaker")) or None
        row = rows.setdefault(
            name,
            {"speaker": name, "count": 0, "duration_seconds": 0.0},
        )
        start = float(segment.get("start", 0))
        end = float(segment.get("end", start))
        row["count"] = int(row["count"]) + 1
        row["duration_seconds"] = float(row["duration_seconds"]) + max(0.0, end - start)

    return list(rows.values())
