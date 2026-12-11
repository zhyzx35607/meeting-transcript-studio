"""本地 JSON 决策记录及其转写片段锚点。"""

from __future__ import annotations

import json
import math
import os
import tempfile
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def list_decisions(path: Path) -> list[dict[str, Any]]:
    """读取决策记录；文件尚不存在时返回空列表。"""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("已保存的决策记录格式无效")
    return value


def clear_decisions(path: Path) -> None:
    """清除旧会议对应的决策记录。"""
    _save(path, [])


def create_decision(
    path: Path,
    segments: list[dict[str, Any]],
    request: dict[str, Any],
) -> dict[str, Any]:
    """从转写片段创建决策，并保存发言人、时间戳和原文位置。"""
    if not isinstance(request, dict):
        raise TypeError("决策请求格式无效")
    segment_index = request.get("segment_index")
    if not isinstance(segment_index, int) or isinstance(segment_index, bool):
        raise TypeError("原文片段位置无效")
    if segment_index < 0 or segment_index >= len(segments):
        raise ValueError("原文片段位置已失效，请刷新后重试")
    segment = segments[segment_index]
    segment_text = segment.get("text")
    if not isinstance(segment_text, str) or not segment_text.strip():
        raise ValueError("所选原文没有可用文字")
    title = request.get("title")
    if not isinstance(title, str):
        raise TypeError("决策标题必须是文字")
    if not title.strip():
        raise ValueError("决策标题不能为空")
    if len(title.strip()) > 1000:
        raise ValueError("决策标题不能超过 1000 个字符")
    source_text = request.get("source_text")
    if source_text is not None and not isinstance(source_text, str):
        raise TypeError("原文摘录必须是文字")

    source_quote = (source_text if source_text is not None else segment_text).strip()
    if not source_quote:
        raise ValueError("请选择转写原文作为决策依据")
    char_start = request.get("char_start")
    char_end = request.get("char_end")
    if char_start is None and char_end is None:
        matches = [
            index for index in range(len(segment_text))
            if segment_text.startswith(source_quote, index)
        ]
        if len(matches) != 1:
            raise ValueError("原文摘录重复或已失效，请从选中片段创建决策")
        char_start = matches[0]
        char_end = char_start + len(source_quote)
    elif (
        not isinstance(char_start, int) or isinstance(char_start, bool)
        or not isinstance(char_end, int) or isinstance(char_end, bool)
    ):
        raise TypeError("原文字符位置无效")
    if char_start < 0 or char_end <= char_start or char_end > len(segment_text):
        raise ValueError("原文摘录必须来自所选转写片段")
    if segment_text[char_start:char_end] != source_quote:
        raise ValueError("原文摘录必须与所选转写位置一致")
    decision_title = _text(title, "决策标题", required=True)
    start = _timestamp(segment.get("start", 0), "开始时间")
    end = _timestamp(segment.get("end", start), "结束时间")
    if end < start:
        raise ValueError("原文片段的结束时间不能早于开始时间")

    decision = {
        "id": uuid.uuid4().hex,
        "title": decision_title,
        "segment_index": segment_index,
        "source_text": source_quote,
        "segment_text": segment_text,
        "speaker": _text(segment.get("speaker") or "", "发言人", limit=100),
        "start": start,
        "end": end,
        "char_start": char_start,
        "char_end": char_start + len(source_quote),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    decisions = list_decisions(path)
    decisions.append(decision)
    _save(path, decisions)
    return decision


def update_decision(
    path: Path, decision_id: str, fields: dict[str, Any]
) -> dict[str, Any]:
    """编辑决策文字，保留原始转写锚点。"""
    if not isinstance(fields, dict) or not fields or set(fields) != {"title"}:
        raise ValueError("决策编辑字段无效")
    decisions = list_decisions(path)
    decision = next((row for row in decisions if row.get("id") == decision_id), None)
    if decision is None:
        raise ValueError("找不到该决策，请刷新后重试")
    decision["title"] = _text(fields["title"], "决策标题", required=True)
    _save(path, decisions)
    return decision


def delete_decision(path: Path, decision_id: str) -> dict[str, Any]:
    """删除决策并返回被删除的记录。"""
    decisions = list_decisions(path)
    decision = next((row for row in decisions if row.get("id") == decision_id), None)
    if decision is None:
        raise ValueError("找不到该决策，请刷新后重试")
    decisions.remove(decision)
    _save(path, decisions)
    return decision


def rename_speaker_references(
    path: Path, renames: Mapping[str, str]
) -> list[dict[str, Any]]:
    """同步已保存决策中的发言人名称。"""
    decisions = list_decisions(path)
    changed = False
    for decision in decisions:
        speaker = decision.get("speaker")
        if isinstance(speaker, str) and speaker in renames:
            new_name = renames[speaker]
            if new_name != speaker:
                decision["speaker"] = new_name
                changed = True
    if changed:
        _save(path, decisions)
    return decisions


def reanchor_decisions(
    path: Path, segments: list[dict[str, Any]], anchors: Any
) -> list[dict[str, Any]]:
    """根据当前转写更新决策锚点，确保原文摘录仍然一致。"""
    if not isinstance(anchors, list):
        raise TypeError("决策锚点列表无效")

    decisions = list_decisions(path)
    by_id = {decision.get("id"): decision for decision in decisions}
    seen: set[str] = set()
    updates: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for anchor in anchors:
        if not isinstance(anchor, dict) or set(anchor) != {
            "id", "segment_index", "char_start", "char_end"
        }:
            raise ValueError("决策锚点字段无效")
        decision_id = anchor["id"]
        segment_index = anchor["segment_index"]
        char_start = anchor["char_start"]
        char_end = anchor["char_end"]
        if not isinstance(decision_id, str) or not decision_id or decision_id in seen:
            raise ValueError("决策编号无效")
        seen.add(decision_id)
        if decision_id not in by_id:
            raise ValueError("找不到该决策，请刷新后重试")
        if not isinstance(segment_index, int) or isinstance(segment_index, bool):
            raise TypeError("原文片段位置无效")
        if segment_index < 0 or segment_index >= len(segments):
            raise ValueError("原文片段位置已失效，请刷新后重试")
        if any(not isinstance(value, int) or isinstance(value, bool) for value in (char_start, char_end)):
            raise TypeError("原文字符位置无效")
        segment = segments[segment_index]
        segment_text = segment.get("text")
        if not isinstance(segment_text, str) or not segment_text.strip():
            raise ValueError("所选原文没有可用文字")
        if char_start < 0 or char_end <= char_start or char_end > len(segment_text):
            raise ValueError("原文锚点位置已失效，请刷新后重试")
        source_text = segment_text[char_start:char_end]
        if source_text != by_id[decision_id].get("source_text"):
            raise ValueError("原文锚点必须与决策保存的原文摘录一致")
        start = _timestamp(segment.get("start", 0), "开始时间")
        end = _timestamp(segment.get("end", start), "结束时间")
        if end < start:
            raise ValueError("原文片段的结束时间不能早于开始时间")
        updates.append((by_id[decision_id], {
            "segment_index": segment_index,
            "char_start": char_start,
            "char_end": char_end,
            "source_text": source_text,
            "segment_text": segment_text,
            "speaker": _text(segment.get("speaker") or "", "发言人", limit=100),
            "start": start,
            "end": end,
        }))

    for decision, fields in updates:
        decision.update(fields)
    if updates:
        _save(path, decisions)
    return [decision for decision, _ in updates]


def _save(path: Path, decisions: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix="decision-log-", delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(decisions, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
        os.replace(temporary_path, path)
    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def _text(value: Any, label: str, *, required: bool = False, limit: int = 1000) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label}必须是文字")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{label}不能为空")
    if len(value) > limit:
        raise ValueError(f"{label}不能超过 {limit} 个字符")
    return value


def _timestamp(value: Any, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError(f"原文片段{label}无效")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"原文片段{label}无效") from error
    if number < 0 or not math.isfinite(number):
        raise ValueError(f"原文片段{label}无效")
    return number
