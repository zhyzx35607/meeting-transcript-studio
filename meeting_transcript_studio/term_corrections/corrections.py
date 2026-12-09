"""预览并按选择修正转写文本，保留片段时间和说话人字段。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from ..transcript_search.search import _occurrences


def preview_replacements(
    segments: Iterable[Mapping[str, object]], find_text: str, replacement_text: str
) -> dict[str, object]:
    """为每个匹配位置提供原片段和单次替换后的预览。"""
    matches: list[dict[str, object]] = []
    if not find_text:
        return {"find": find_text, "replacement": replacement_text, "count": 0, "matches": matches}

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
    """应用所选预览项并返回新片段列表，不改动源列表或元数据。"""
    segment_list = [dict(segment) for segment in segments]
    selected = set(selected_ids)
    if not selected or not find_text:
        return segment_list

    for segment_index, segment in enumerate(segment_list):
        text = str(segment.get("text") or "")
        selected_spans = [
            span
            for span in _occurrences(text, find_text)
            if f"{segment_index}:{span[0]}:{span[1]}" in selected
        ]
        for start, end in sorted(selected_spans, reverse=True):
            text = f"{text[:start]}{replacement_text}{text[end:]}"
        if selected_spans:
            segment["text"] = text
    return segment_list
