"""对带时间戳的转写片段执行发言人查询和汇总。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any


def _speaker_name(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def group_segments_by_speaker(
    segments: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """按首次出现顺序整理片段，并保留每个片段的完整字段。

    发言人姓名会在分组键中去除首尾空白；缺失、空白或非字符串姓名统一归入
    ``None``。输入片段不会被修改，分组中的片段是对应 mapping 的浅拷贝。
    """
    groups: list[dict[str, Any]] = []
    indexes: dict[str | None, int] = {}
    for segment in segments:
        speaker = _speaker_name(segment.get("speaker")) or None
        index = indexes.get(speaker)
        if index is None:
            index = len(groups)
            indexes[speaker] = index
            groups.append({"speaker": speaker, "segments": []})
        groups[index]["segments"].append(dict(segment))
    return groups


def summarize_segments_by_speaker(
    segments: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """返回按发言人整理的摘要数据及标注可用性提示。

    只要至少有一个有效的发言人姓名，摘要即可按发言人整理；若同时存在未标注
    片段，未标注片段仍保留在 ``speaker=None`` 分组中，并通过 ``warning`` 提示。
    """
    groups = group_segments_by_speaker(segments)
    has_named_speaker = any(group["speaker"] is not None for group in groups)
    has_unlabelled = any(group["speaker"] is None for group in groups)
    warning: str | None = None
    if not has_named_speaker:
        warning = "请先补充发言人标注，才能按发言人整理摘要"
    elif has_unlabelled:
        warning = "部分片段尚未标注发言人，未标注片段已单独归组"
    return {
        "can_summarize": has_named_speaker,
        "warning": warning,
        "groups": groups,
    }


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
