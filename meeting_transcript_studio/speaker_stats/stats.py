"""根据现有转写片段汇总会议发言分布。"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

from ..speaker_labels import list_speakers


def summarize_speaker_stats(
    segments: Iterable[Mapping[str, Any]], speakers: Iterable[str] = ()
) -> list[dict[str, str | int | float | None]]:
    """返回各发言人的片段数、发言秒数，以及时长和轮次占比。

    每个转写片段按一轮发言计数。未标注片段计入 ``speaker=None``，因此占比涵盖
    会议中的全部转写内容。占比使用 0 到 1 的小数表示。
    """
    segment_list = list(segments)
    rows: dict[str | None, dict[str, str | int | float | None]] = {
        name: {
            "speaker": name,
            "count": 0,
            "duration_seconds": 0.0,
        }
        for name in list_speakers(segment_list, speakers)
    }
    total_duration = 0.0
    total_count = 0

    for segment in segment_list:
        speaker = segment.get("speaker")
        name = speaker.strip() if isinstance(speaker, str) else ""
        name = name or None
        row = rows.setdefault(
            name,
            {"speaker": name, "count": 0, "duration_seconds": 0.0},
        )
        start = _finite_time(segment.get("start", 0.0), 0.0)
        end = _finite_time(segment.get("end", start), start)
        duration = max(0.0, end - start)
        row["count"] = int(row["count"]) + 1
        row["duration_seconds"] = float(row["duration_seconds"]) + duration
        total_count += 1
        total_duration += duration

    for row in rows.values():
        row["duration_share"] = (
            float(row["duration_seconds"]) / total_duration if total_duration else 0.0
        )
        row["count_share"] = int(row["count"]) / total_count if total_count else 0.0
    return list(rows.values())


def _finite_time(value: object, fallback: float) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return fallback
    try:
        number = float(value)
    except OverflowError:
        return fallback
    return number if math.isfinite(number) else fallback
