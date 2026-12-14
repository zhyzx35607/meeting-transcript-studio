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
        if isinstance(speaker, str):
            clean_speaker = speaker.strip()
            if clean_speaker in renames:
                renamed["speaker"] = renames[clean_speaker]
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

    clean_renames: dict[str, str] = {}
    for old_name, new_name in renames.items():
        if not isinstance(old_name, str) or not old_name.strip():
            raise ValueError("原发言人姓名不能为空")
        old_name = old_name.strip()
        if old_name not in current_speakers:
            raise ValueError(f"找不到发言人：{old_name}")
        if old_name in clean_renames:
            raise ValueError(f"重复指定发言人：{old_name}")
        if not isinstance(new_name, str) or not new_name.strip():
            raise ValueError("发言人姓名不能为空")
        clean_renames[old_name] = new_name.strip()

    renamed_names = [clean_renames.get(name, name) for name in current_speakers]
    if len(set(renamed_names)) != len(renamed_names):
        raise ValueError("改名后发言人姓名不能重复")

    renamed_segments = rename_speaker_segments(segments, clean_renames)
    return renamed_segments, renamed_names


def merge_speakers(
    segments: Sequence[Mapping[str, Any]],
    speakers: Iterable[str],
    source: str,
    target: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """将一个发言人归并到另一个发言人，并保留片段原有内容。"""
    current_speakers = list_speakers(segments, speakers)
    source = source.strip() if isinstance(source, str) else ""
    target = target.strip() if isinstance(target, str) else ""
    if not source or not target:
        raise ValueError("请选择要合并的发言人和目标发言人")
    if source == target:
        raise ValueError("要合并的发言人与目标发言人不能相同")
    if source not in current_speakers:
        raise ValueError(f"找不到要合并的发言人：{source}")
    if target not in current_speakers:
        raise ValueError(f"找不到目标发言人：{target}")

    merged_segments = rename_speaker_segments(segments, {source: target})
    merged_speakers = [name for name in current_speakers if name != source]
    return merged_segments, merged_speakers
