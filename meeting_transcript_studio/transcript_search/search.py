"""按字面内容搜索带时间戳的转写片段。"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from datetime import date

_NO_MATCH_MESSAGE = "没有找到匹配内容。"
_NO_TIMESTAMP_MESSAGE = "该命中片段没有可用的开始时间戳，无法跳转播放。"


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


def _timestamp(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        if not math.isfinite(value) or value < 0:
            return None
    except OverflowError:
        return None
    return value


def search_transcript(
    segments: Iterable[Mapping[str, object]],
    query: str,
    *,
    context_chars: int = 48,
    speaker: str | None = None,
    unlabeled: bool = False,
) -> dict[str, object]:
    """返回字面匹配或无关键词筛选片段的源索引、时间戳和上下文。"""
    if not isinstance(query, str):
        raise TypeError("搜索关键词必须是字符串")
    if speaker is not None and not isinstance(speaker, str):
        raise TypeError("发言人筛选必须是字符串")
    if not isinstance(unlabeled, bool):
        raise TypeError("未标注筛选必须是布尔值")
    if speaker is not None and unlabeled:
        raise ValueError("不能同时筛选指定发言人和未标注片段")
    selected_speaker = speaker.strip() if speaker is not None else None
    if not query and not selected_speaker and not unlabeled:
        return {"query": query, "count": 0, "results": []}

    results: list[dict[str, object]] = []
    for segment_index, segment in enumerate(segments):
        segment_speaker = segment.get("speaker")
        segment_speaker_name = segment_speaker.strip() if isinstance(segment_speaker, str) else ""
        if selected_speaker and segment_speaker_name != selected_speaker:
            continue
        if unlabeled and segment_speaker_name:
            continue
        text = str(segment.get("text") or "")
        start_time = _timestamp(segment.get("start"))
        end_time = _timestamp(segment.get("end"))
        if start_time is not None and end_time is not None and end_time < start_time:
            end_time = None
        matches = _occurrences(text, query) if query else [(0, len(text))]
        for occurrence, (start, end) in enumerate(matches, start=1):
            results.append(
                {
                    "id": f"{segment_index}:{start}:{end}",
                    "segment_index": segment_index,
                    "occurrence": occurrence,
                    "start": start_time,
                    "end": end_time,
                    "speaker": segment_speaker,
                    "text": text,
                    "context": _context(text, start, end, max(0, context_chars)) if query else text,
                    "match": text[start:end],
                    "match_start": start,
                    "match_end": end,
                    "timestamp_available": start_time is not None,
                    "timestamp_message": "" if start_time is not None else _NO_TIMESTAMP_MESSAGE,
                }
            )
    response: dict[str, object] = {"query": query, "count": len(results), "results": results}
    if not results:
        response["message"] = _NO_MATCH_MESSAGE
    return response


def _date_filter(value: str | None, label: str) -> date | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise TypeError(f"{label}必须使用 YYYY-MM-DD 格式")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{label}必须使用 YYYY-MM-DD 格式") from error
    if parsed.isoformat() != value:
        raise ValueError(f"{label}必须使用 YYYY-MM-DD 格式")
    return parsed


def search_meetings(
    meetings: Iterable[Mapping[str, object]],
    query: str,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    meeting_id: str | None = None,
    speaker: str | None = None,
    context_chars: int = 48,
) -> dict[str, object]:
    """跨会议搜索片段，并返回可直接定位的会议、片段和命中信息。"""
    if not isinstance(query, str):
        raise TypeError("搜索关键词必须是字符串")
    if speaker is not None and not isinstance(speaker, str):
        raise TypeError("发言人筛选必须是字符串")
    start_date = _date_filter(date_from, "开始日期")
    end_date = _date_filter(date_to, "结束日期")
    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError("开始日期不能晚于结束日期")
    selected_id = meeting_id or None
    results: list[dict[str, object]] = []
    for meeting in meetings:
        current_id = meeting.get("id")
        if not isinstance(current_id, str) or not current_id:
            raise ValueError("会议 ID 无效")
        if selected_id is not None and current_id != selected_id:
            continue

        meeting_name = meeting.get("meeting_name")
        meeting_date = meeting.get("meeting_date")
        if not isinstance(meeting_date, str):
            meeting_date = ""
        if start_date is not None or end_date is not None:
            try:
                current_date = date.fromisoformat(meeting_date)
            except ValueError:
                continue
            if start_date is not None and current_date < start_date:
                continue
            if end_date is not None and current_date > end_date:
                continue

        meeting_results = search_transcript(
            meeting.get("segments", []),
            query,
            context_chars=context_chars,
            speaker=speaker,
        )["results"]
        for result in meeting_results:
            meeting_result = dict(result)
            meeting_result.update(
                {
                    "id": f"{current_id}:{result['id']}",
                    "meeting_id": current_id,
                    "meeting_name": str(meeting_name or "未命名会议"),
                    "meeting_date": meeting_date,
                }
            )
            results.append(meeting_result)

    response: dict[str, object] = {"query": query, "count": len(results), "results": results}
    if query and not results:
        response["message"] = _NO_MATCH_MESSAGE
    return response
