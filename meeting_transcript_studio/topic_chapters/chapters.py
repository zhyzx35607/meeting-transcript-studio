"""从带时间戳的转写片段生成可编辑的议题章节。"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

_CHINESE = re.compile(r"[\u3400-\u9fff]+")
_WORDS = re.compile(r"[a-z0-9][a-z0-9'-]*", re.IGNORECASE)
_SENTENCES = re.compile(r"[^。？！!?；;\n]+[。？！!?；;]?")
_FILLER = (
    "我们今天", "我们现在", "然后呢", "然后", "那个", "这个", "就是", "其实",
    "呃", "嗯", "啊", "好吧", "好的",
)
_STOPWORDS = {
    "大家", "可以", "需要", "应该", "可能", "因为", "所以", "关于", "对于",
    "目前", "现在", "已经", "进行", "一下", "一个", "一些", "不是", "没有",
    "如果", "这个", "那个", "我们", "你们", "他们", "然后", "就是", "其实",
}


def generate_chapters(
    segments: Sequence[Mapping[str, Any]],
) -> list[dict[str, float | str]]:
    """按长停顿、明显议题变化和最长时长切分转写，并从原文提取标题。

    输入片段需按开始时间排序，时间以秒计。返回的 ``end`` 是章节内片段的最晚
    结束时间，章节使用半开时间区间 ``[start, end)``。没有实际时长的片段不能
    映射到可播放位置，因此不会用于生成章节。
    """
    rows = _validated_segments(segments)
    if not rows:
        return []

    suffix_end = [0.0] * len(rows)
    suffix_end[-1] = rows[-1]["end"]
    for index in range(len(rows) - 2, -1, -1):
        suffix_end[index] = max(rows[index]["end"], suffix_end[index + 1])

    boundaries: list[int] = []
    chapter_start = 0
    chapter_end = rows[0]["end"]
    for index in range(1, len(rows)):
        gap = rows[index]["start"] - rows[index - 1]["end"]
        duration = chapter_end - rows[chapter_start]["start"]
        remaining = suffix_end[index] - rows[index]["start"]
        can_split = rows[index]["start"] >= chapter_end
        split_for_gap = gap >= 45 and can_split
        split_for_topic = (
            can_split
            and duration >= 90
            and remaining >= 60
            and index - chapter_start >= 3
            and len(rows) - index >= 3
            and _topic_similarity(rows[max(chapter_start, index - 3):index], rows[index:index + 3]) <= 0.06
        )
        split_for_length = duration >= 600 and can_split
        if split_for_gap or split_for_topic or split_for_length:
            boundaries.append(index)
            chapter_start = index
            chapter_end = rows[index]["end"]
        else:
            chapter_end = max(chapter_end, rows[index]["end"])

    groups: list[tuple[int, int]] = []
    first = 0
    for boundary in boundaries:
        groups.append((first, boundary))
        first = boundary
    groups.append((first, len(rows)))

    return [
        {
            "title": _chapter_title(rows[start_index:end_index]),
            "start": rows[start_index]["start"],
            "end": max(row["end"] for row in rows[start_index:end_index]),
        }
        for start_index, end_index in groups
    ]


def _validated_segments(
    segments: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    if isinstance(segments, (str, bytes)) or not isinstance(segments, Sequence):
        raise TypeError("转写片段必须是列表")

    rows: list[dict[str, Any]] = []
    previous_start = -math.inf
    for segment in segments:
        if not isinstance(segment, Mapping):
            raise TypeError("转写片段格式无效")
        text = segment.get("text")
        start = segment.get("start")
        end = segment.get("end")
        if not isinstance(text, str):
            raise TypeError("转写片段文字无效")
        if (
            not isinstance(start, (int, float))
            or isinstance(start, bool)
            or not isinstance(end, (int, float))
            or isinstance(end, bool)
        ):
            raise TypeError("转写片段时间无效")
        start = float(start)
        end = float(end)
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start:
            raise ValueError("转写片段时间范围无效")
        if start < previous_start:
            raise ValueError("转写片段必须按开始时间排序")
        previous_start = start
        if text.strip() and end > start:
            rows.append({"text": text.strip(), "start": start, "end": end})
    return rows


def _topic_tokens(text: str) -> Counter[str]:
    tokens: Counter[str] = Counter()
    for run in _CHINESE.findall(text.lower()):
        cleaned = run
        for filler in _FILLER:
            cleaned = cleaned.replace(filler, "")
        cleaned = cleaned.strip()
        if cleaned in _STOPWORDS:
            continue
        tokens.update(
            token for index in range(len(cleaned) - 1)
            if (token := cleaned[index:index + 2]) not in _STOPWORDS
        )
        tokens.update(
            token for index in range(len(cleaned) - 2)
            if (token := cleaned[index:index + 3]) not in _STOPWORDS
        )
    for word in _WORDS.findall(text.lower()):
        if len(word) > 1 and word not in _STOPWORDS:
            tokens[word] += 1
    return tokens


def _topic_similarity(left: Sequence[Mapping[str, Any]], right: Sequence[Mapping[str, Any]]) -> float:
    left_terms: Counter[str] = Counter()
    right_terms: Counter[str] = Counter()
    for segment in left:
        left_terms.update(_topic_tokens(segment["text"]))
    for segment in right:
        right_terms.update(_topic_tokens(segment["text"]))
    if not left_terms or not right_terms:
        return 1.0
    shared = left_terms.keys() & right_terms.keys()
    dot = sum(left_terms[token] * right_terms[token] for token in shared)
    left_norm = math.sqrt(sum(count * count for count in left_terms.values()))
    right_norm = math.sqrt(sum(count * count for count in right_terms.values()))
    return dot / (left_norm * right_norm)


def _chapter_title(segments: Sequence[Mapping[str, Any]]) -> str:
    text = " ".join(segment["text"] for segment in segments)
    candidates = [part.strip() for part in _SENTENCES.findall(text) if part.strip()]
    if not candidates:
        return "未命名议题"

    chapter_terms = Counter()
    for segment in segments:
        chapter_terms.update(_topic_tokens(segment["text"]))

    def score(sentence: str) -> tuple[float, int]:
        terms = _topic_tokens(sentence)
        relevance = sum(count / chapter_terms[term] for term, count in terms.items() if term in chapter_terms)
        return relevance + min(len(sentence), 50) / 100, len(sentence)

    title = max(candidates, key=score)
    for filler in _FILLER:
        if title.startswith(filler):
            title = title[len(filler):].lstrip(" ，,：:。")
    if not title:
        title = candidates[0]
    title = re.sub(r"\s+", " ", title).strip(" ，,：:。；;")
    if len(title) > 36:
        title = title[:35].rstrip(" ，,：:。；;") + "…"
    return title or "未命名议题"
