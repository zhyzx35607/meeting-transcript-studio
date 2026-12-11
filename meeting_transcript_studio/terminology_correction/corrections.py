"""预览、应用并撤销会议转写中的术语纠正。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from ..transcript_search.search import _occurrences


def preview_replacements(
    segments: Iterable[Mapping[str, object]], find_text: str, replacement_text: str
) -> dict[str, object]:
    """列出每个匹配位置及该位置单独替换后的片段预览。"""
    matches: list[dict[str, object]] = []
    if find_text:
        for segment_index, segment in enumerate(segments):
            text = str(segment.get("text") or "")
            for occurrence, (start, end) in enumerate(_occurrences(text, find_text), start=1):
                matches.append(
                    {
                        "id": f"{segment_index}:{start}:{end}",
                        "segment_index": segment_index,
                        "occurrence": occurrence,
                        "start": segment.get("start", 0),
                        "end": segment.get("end", 0),
                        "speaker": segment.get("speaker"),
                        "before": text,
                        "after": f"{text[:start]}{replacement_text}{text[end:]}",
                        "match": text[start:end],
                        "match_start": start,
                        "match_end": end,
                    }
                )
    return {
        "find": find_text,
        "replacement": replacement_text,
        "count": len(matches),
        "matches": matches,
    }


def apply_selected_replacements(
    segments: Iterable[Mapping[str, object]],
    find_text: str,
    replacement_text: str,
    selected_ids: Iterable[str],
) -> list[dict[str, object]]:
    """只应用已选择的命中，返回副本并保留其他片段字段。"""
    updated = [dict(segment) for segment in segments]
    selected = set(selected_ids)
    if not selected or not find_text:
        return updated

    for segment_index, segment in enumerate(updated):
        text = str(segment.get("text") or "")
        spans = [
            span
            for span in _occurrences(text, find_text)
            if f"{segment_index}:{span[0]}:{span[1]}" in selected
        ]
        for start, end in sorted(spans, reverse=True):
            text = f"{text[:start]}{replacement_text}{text[end:]}"
        if spans:
            segment["text"] = text
    return updated


def build_undo_patches(
    segments: Sequence[Mapping[str, object]],
    matches: Iterable[Mapping[str, object]],
    selected_ids: Iterable[str],
    replacement_text: str,
    updated_segments: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    """为已应用的命中生成撤销补丁，可在保存后用于恢复原文。"""
    selected = set(selected_ids)
    if not selected:
        return []

    spans_by_segment: dict[int, list[tuple[int, int]]] = {}
    for match in matches:
        if match.get("id") not in selected:
            continue
        segment_index = match.get("segment_index")
        start = match.get("match_start")
        end = match.get("match_end")
        if (
            not isinstance(segment_index, int)
            or isinstance(segment_index, bool)
            or not 0 <= segment_index < len(segments)
            or not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
            or not 0 <= start <= end
        ):
            raise ValueError("所选匹配项格式无效")
        spans_by_segment.setdefault(segment_index, []).append((start, end))

    patches: list[dict[str, object]] = []
    for segment_index, spans in sorted(spans_by_segment.items()):
        source_text = str(segments[segment_index].get("text") or "")
        updated_text = str(updated_segments[segment_index].get("text") or "")
        if any(end > len(source_text) for _, end in spans):
            raise ValueError("所选匹配项已过期")

        items: list[dict[str, object]] = []
        offset = 0
        for start, end in sorted(spans):
            after_start = start + offset
            items.append(
                {
                    "after_start": after_start,
                    "after_end": after_start + len(replacement_text),
                    "source_start": start,
                    "before": source_text[start:end],
                }
            )
            offset += len(replacement_text) - (end - start)
        patches.append(
            {
                "segment_index": segment_index,
                "after_text": updated_text,
                "patches": items,
            }
        )
    return patches


__all__ = [
    "apply_selected_replacements",
    "build_undo_patches",
    "preview_replacements",
]
