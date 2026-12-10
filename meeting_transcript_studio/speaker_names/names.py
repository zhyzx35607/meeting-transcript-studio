"""将一次发言人改名同步到会议中的所有转写片段。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ..speaker_labels import list_speakers


def rename_speaker_segments(
    segments: Iterable[Mapping[str, Any]], renames: Mapping[str, str]
) -> list[dict[str, Any]]:
    """返回应用改名后的片段副本。"""
    renamed_segments: list[dict[str, Any]] = []
    for segment in segments:
        renamed = dict(segment)
        speaker = renamed.get("speaker")
        if isinstance(speaker, str) and speaker in renames:
            renamed["speaker"] = renames[speaker]
        renamed_segments.append(renamed)
    return renamed_segments


def rename_speakers(
    segments: Sequence[Mapping[str, Any]],
    speakers: Iterable[str],
    renames: Mapping[str, str],
) -> tuple[list[dict[str, Any]], list[str]]:
    """校验发言人改名并返回更新后的片段和姓名列表。"""
    current_speakers = list_speakers(segments, speakers)
    if not renames:
        raise ValueError("请至少填写一项发言人改名")

    for old_name, new_name in renames.items():
        if old_name not in current_speakers:
            raise ValueError(f"找不到发言人：{old_name}")
        if not new_name:
            raise ValueError("发言人姓名不能为空")

    renamed_names = [renames.get(name, name) for name in current_speakers]
    if len(set(renamed_names)) != len(renamed_names):
        raise ValueError("改名后发言人姓名不能重复")

    renamed_segments = rename_speaker_segments(segments, renames)
    return renamed_segments, renamed_names
