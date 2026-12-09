"""按字面内容搜索带时间戳的转写片段。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping


def _folded_text(text: str) -> tuple[str, list[int]]:
    folded: list[str] = []
    source_positions: list[int] = []
    for index, character in enumerate(text):
        value = character.casefold()
        folded.append(value)
        source_positions.extend([index] * len(value))
    return "".join(folded), source_positions


def _occurrences(text: str, query: str) -> list[tuple[int, int]]:
    folded_text, source_positions = _folded_text(text)
    folded_query = query.casefold()
    found: list[tuple[int, int]] = []
    offset = 0
    while (position := folded_text.find(folded_query, offset)) >= 0:
        end = position + len(folded_query)
        starts_at_character = position == 0 or source_positions[position - 1] != source_positions[position]
        ends_at_character = end == len(source_positions) or source_positions[end - 1] != source_positions[end]
        if starts_at_character and ends_at_character:
            found.append((source_positions[position], source_positions[end - 1] + 1))
            offset = end
        else:
            offset = position + 1
    return found


def _context(text: str, start: int, end: int, width: int) -> str:
    left = max(0, start - width)
    right = min(len(text), end + width)
    prefix = "…" if left else ""
    suffix = "…" if right < len(text) else ""
    return f"{prefix}{text[left:start]}⟦{text[start:end]}⟧{text[end:right]}{suffix}"


def search_transcript(
    segments: Iterable[Mapping[str, object]], query: str, *, context_chars: int = 48
) -> dict[str, object]:
    """返回每个字面匹配及其片段索引、时间戳和上下文。"""
    if not query:
        return {"query": query, "count": 0, "results": []}

    results: list[dict[str, object]] = []
    for segment_index, segment in enumerate(segments):
        text = str(segment.get("text") or "")
        for occurrence, (start, end) in enumerate(_occurrences(text, query), start=1):
            results.append(
                {
                    "id": f"{segment_index}:{start}:{end}",
                    "segment_index": segment_index,
                    "occurrence": occurrence,
                    "start": segment.get("start", 0),
                    "end": segment.get("end", 0),
                    "speaker": segment.get("speaker"),
                    "text": text,
                    "context": _context(text, start, end, max(0, context_chars)),
                    "match": text[start:end],
                    "match_start": start,
                    "match_end": end,
                }
            )
    return {"query": query, "count": len(results), "results": results}
