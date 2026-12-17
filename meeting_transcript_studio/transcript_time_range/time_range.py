"""按时间范围筛选转写片段并保留原始时间信息导出。"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping


def _time_value(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{label}必须是秒数")
    try:
        seconds = float(value)
    except OverflowError as error:
        raise ValueError(f"{label}无效") from error
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError(f"{label}无效")
    return seconds


def _segment_time(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        seconds = float(value)
    except OverflowError:
        return None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return seconds


def filter_segments_by_time_range(
    segments: Iterable[Mapping[str, object]], start: float, end: float
) -> list[Mapping[str, object]]:
    """按闭区间筛选与 ``[start, end]`` 相交的片段，保留输入顺序和原始字段。"""
    start_seconds = _time_value(start, "开始时间")
    end_seconds = _time_value(end, "结束时间")
    if start_seconds > end_seconds:
        raise ValueError("开始时间不能晚于结束时间")

    selected: list[Mapping[str, object]] = []
    for segment in segments:
        segment_start = _segment_time(segment.get("start"))
        segment_end = _segment_time(segment.get("end"))
        if segment_start is None or segment_end is None or segment_start > segment_end:
            continue
        if segment_start <= end_seconds and segment_end >= start_seconds:
            selected.append(segment)
    return selected
