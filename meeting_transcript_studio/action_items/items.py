"""行动项的本地 JSON 存储和 Markdown/CSV 导出。"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import tempfile
import uuid
from collections.abc import Mapping
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

STATUSES = {"open", "done"}

_ACTION_CUES = (
    "需要", "需由", "请", "麻烦", "记得", "务必", "必须", "负责", "跟进",
    "提交", "完成", "联系", "通知", "安排", "准备", "整理", "复核", "审核",
    "确认", "更新", "发送", "发给", "补充", "推进", "处理", "落实", "建立",
    "输出", "提供", "发起", "收集", "写好", "过一遍", "发布", "上线", "评估",
    "排查", "验证", "测试", "修复", "检查", "预定", "预订", "我来", "我会",
    "我负责", "我跟进", "我们来", "我们会",
)
_ENGLISH_ACTION = re.compile(
    r"\b(?:need(?:s)? to|should|must|please|follow up|send|submit|prepare|"
    r"review|confirm|update|contact|schedule|organize|complete|finish|"
    r"check|test|fix|share|draft|deliver|coordinate|track|launch)\b",
    re.IGNORECASE,
)
_NEGATED_ACTION = re.compile(
    r"(?:不需要|不必|无须|无需|不用|没必要|不要|不能|无法|未能|不再|没|未)"
    r"\s*(?:再|继续)?\s*(?:需要|负责|跟进|提交|完成|联系|通知|安排|准备|整理|"
    r"复核|审核|确认|更新|发送|补充|推进|处理|落实|建立|输出|提供|发起|收集|"
    r"写好|发布|上线|评估|排查|验证|测试|修复|检查|预定|预订|协调|跟踪)|"
    r"\b(?:do not|don't|does not|doesn't|did not|didn't|cannot|can't|will not|"
    r"won't|should not|shouldn't|must not|mustn't)\s+(?:(?:need|have)\s+to\s+)?"
    r"(?:send|submit|prepare|review|confirm|update|contact|schedule|organize|"
    r"complete|finish|check|test|fix|share|draft|deliver|coordinate|track|launch)\b",
    re.IGNORECASE,
)
_COMPLETED_ACTION = re.compile(
    r"(?:已经|已)(?:完成|提交|通知|处理|发送)|(?:完成|提交|通知|处理|发送)了"
)
_FOLLOWUP_ACTION = re.compile(r"(?:还需要|仍需|接下来|之后需要|还要|后续需要|继续|还得)")
_ENGLISH_PASSIVE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being)\s+"
    r"(?:[a-z]+(?:ed|en)|done|sent|made|built|known|written|held|given|taken|"
    r"shown|found|left|put|cut)\s+by\b",
    re.IGNORECASE,
)
_ENGLISH_NON_OWNER_SUBJECTS = frozenset(
    {
        "a", "an", "can", "could", "did", "do", "does", "he", "i", "it", "may",
        "might", "must", "need", "needs", "please", "shall", "she", "should", "that",
        "the", "they", "this", "those", "these", "we", "will", "would", "you",
    }
)
_CHINESE_SENTENCES = re.compile(r"[^。！？!?；;.\n]+[。！？!?；;.]?|\n+")
_DATE_IN_TEXT = re.compile(
    r"(?<!\d)(20\d{2})(?:-(\d{1,2})-(\d{1,2})|年(\d{1,2})月(\d{1,2})日?)"
)
_OWNER_ACTION = (
    r"负责|跟进|推进|处理|联系|通知|整理|复核|审核|确认|更新|发送|准备|提交|"
    r"完成|安排|验证|测试|修复|检查|预定|预订|收集|补充|输出|提供|建立|发布|"
    r"上线|评估|排查|协调|跟踪"
)
# 名称只取简短词元，避免把动作词并入负责人。边界还要避开“普通发言人
# 提到要更新”这类没有明确分工的表述。
_OWNER_TOKEN = (
    r"(?:[\u4e00-\u9fff]{1,4}|"
    r"[\u4e00-\u9fff][A-Za-z0-9_.-]{1,16}|"
    r"[A-Z][A-Za-z0-9_.-]*(?:\s+[A-Z][A-Za-z0-9_.-]*)?)"
)
_OWNER_ASSIGNMENT = re.compile(
    rf"(?:由|请|麻烦|让|交给)\s*(?P<assigned>{_OWNER_TOKEN})"
    rf"(?=(?:来|会|将|帮忙?)?(?:{_OWNER_ACTION})|(?:在|于|到|截至|最迟))|"
    rf"(?:^|[，,、；;]\s*)(?P<direct>{_OWNER_TOKEN})"
    rf"(?=(?:来|会|将)?(?:{_OWNER_ACTION}))"
)
_ENGLISH_OWNER = re.compile(
    r"(?:\b(?:need|ask|have)\s+)?(?P<name>[A-Z][A-Za-z0-9_.-]*"
    r"(?:\s+[A-Z][A-Za-z0-9_.-]*)?)(?=\s+(?:will|shall|must|should|can|to)\b)",
    re.IGNORECASE,
)
_FIRST_PERSON_COMMITMENT = re.compile(
    r"(?:我(?:来|会|负责|跟进)|我们(?:来|会)|I'll\b|I will\b|I can\b|"
    r"I(?:'ll| will) (?:take|handle|own|follow up))",
    re.IGNORECASE,
)


def extract_candidates(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """从明确的行动/承诺表述中提取可编辑候选，不自动写入清单。"""
    if not isinstance(segments, list):
        raise TypeError("转写片段必须是列表")

    candidates: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for segment_index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            continue
        segment_text = segment.get("text")
        if not isinstance(segment_text, str) or not segment_text.strip():
            continue

        for match in _CHINESE_SENTENCES.finditer(segment_text):
            raw_text = match.group()
            leading_whitespace = len(raw_text) - len(raw_text.lstrip())
            source_text = raw_text.strip()
            if not source_text or not _is_action_candidate(source_text):
                continue
            key = (segment_index, source_text)
            if key in seen:
                continue
            seen.add(key)
            candidates.append(
                {
                    "segment_index": segment_index,
                    "text": source_text,
                    "source_text": source_text,
                    "char_start": match.start() + leading_whitespace,
                    "char_end": match.start() + leading_whitespace + len(source_text),
                    "assignee": _candidate_assignee(source_text, segment),
                    "due_date": _candidate_due_date(source_text),
                }
            )
    return candidates


def _is_action_candidate(text: str) -> bool:
    if text.lstrip().startswith("请问"):
        return False
    if _NEGATED_ACTION.search(text):
        return False
    if not any(cue in text for cue in _ACTION_CUES) and not _ENGLISH_ACTION.search(text):
        return False
    completed = _COMPLETED_ACTION.search(text)
    return completed is None or _FOLLOWUP_ACTION.search(text, completed.end()) is not None


def _candidate_due_date(text: str) -> str:
    match = _DATE_IN_TEXT.search(text)
    if not match:
        return ""
    year, iso_month, iso_day, chinese_month, chinese_day = match.groups()
    try:
        normalized = date(
            int(year), int(iso_month or chinese_month), int(iso_day or chinese_day)
        )
    except (TypeError, ValueError):
        return ""
    return normalized.isoformat()


def _candidate_assignee(text: str, segment: dict[str, Any]) -> str:
    if _FIRST_PERSON_COMMITMENT.search(text):
        speaker = segment.get("speaker")
        if isinstance(speaker, str) and speaker.strip():
            return speaker.strip()
        return ""
    explicit = _OWNER_ASSIGNMENT.search(text)
    if explicit:
        owner = explicit.group("assigned") or explicit.group("direct")
        if owner:
            return _clean_owner(owner)
    english = _ENGLISH_OWNER.search(text)
    if english and not _ENGLISH_PASSIVE.search(text):
        owner = english.group("name").strip()
        if owner.split()[0].casefold() not in _ENGLISH_NON_OWNER_SUBJECTS:
            return owner
    return ""


def _clean_owner(value: str) -> str:
    """Remove an assignment verb accidentally included in a Chinese name token."""
    owner = value.strip()
    changed = True
    while changed:
        changed = False
        for action in sorted(_OWNER_ACTION.split("|"), key=len, reverse=True):
            if owner.endswith(action) and len(owner) > len(action):
                owner = owner[: -len(action)].strip()
                changed = True
                break
        if not changed and len(owner) > 1 and owner[-1] in "来会将":
            owner = owner[:-1].strip()
            changed = True
    return owner


def list_items(path: Path) -> list[dict[str, Any]]:
    """读取行动项文件；文件尚不存在时返回空列表。"""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("已保存的行动项清单格式无效")
    return value


def clear_items(path: Path) -> None:
    """清空与旧会议关联的行动项。"""
    _save(path, [])


def create_item(
    path: Path,
    segments: list[dict[str, Any]],
    segment_index: int,
    *,
    assignee: str = "",
    due_date: str = "",
    selected_text: str | None = None,
    source_text: str | None = None,
    char_start: int | None = None,
    char_end: int | None = None,
) -> dict[str, Any]:
    """从一条原始转写片段创建行动项，并记录片段和字符位置。"""
    if not isinstance(segment_index, int) or isinstance(segment_index, bool):
        raise TypeError("原文片段位置无效")
    if segment_index < 0 or segment_index >= len(segments):
        raise ValueError("原文片段位置已失效，请刷新后重试")
    segment = segments[segment_index]
    segment_text = segment.get("text")
    if not isinstance(segment_text, str) or not segment_text.strip():
        raise ValueError("所选原文没有可用文字")
    if selected_text is not None and not isinstance(selected_text, str):
        raise TypeError("行动项内容必须是文字")
    if source_text is not None and not isinstance(source_text, str):
        raise TypeError("原文摘录必须是文字")
    task_text = _text(
        selected_text if selected_text is not None else segment_text,
        "行动项内容",
        required=True,
        limit=1000,
    )
    source_quote = (source_text if source_text is not None else task_text).strip()
    if not source_quote:
        raise ValueError("请选择转写原文作为摘录")
    if char_start is None and char_end is None:
        matches = [
            index for index in range(len(segment_text))
            if segment_text.startswith(source_quote, index)
        ]
        if not matches:
            raise ValueError("原文摘录必须来自所选转写片段")
        if len(matches) != 1:
            raise ValueError("原文摘录重复，请指定原文字符位置")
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
    clean_assignee = _text(assignee, "负责人", limit=100)
    clean_due_date = _due_date(due_date)
    start = _timestamp(segment.get("start", 0), "开始时间")
    end = _timestamp(segment.get("end", start), "结束时间")
    if end < start:
        raise ValueError("原文片段的结束时间不能早于开始时间")

    item = {
        "id": uuid.uuid4().hex,
        "text": task_text,
        "assignee": clean_assignee,
        "due_date": clean_due_date,
        "status": "open",
        "segment_index": segment_index,
        "source_text": source_quote,
        "segment_text": segment_text,
        "speaker": _text(segment.get("speaker") or "", "发言人", limit=100),
        "start": start,
        "end": end,
        "char_start": char_start,
        "char_end": char_end,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    items = list_items(path)
    items.append(item)
    _save(path, items)
    return item


def update_item(path: Path, item_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    """编辑行动项文字、负责人、截止日期或完成状态。"""
    allowed = {"text", "assignee", "due_date", "status"}
    if not isinstance(fields, dict) or not fields or set(fields) - allowed:
        raise ValueError("行动项编辑字段无效")
    items = list_items(path)
    item = next((row for row in items if row.get("id") == item_id), None)
    if item is None:
        raise ValueError("找不到该行动项，请刷新后重试")
    if "text" in fields:
        item["text"] = _text(fields["text"], "行动项内容", required=True, limit=1000)
    if "assignee" in fields:
        item["assignee"] = _text(fields["assignee"], "负责人", limit=100)
    if "due_date" in fields:
        item["due_date"] = _due_date(fields["due_date"])
    if "status" in fields:
        status = fields["status"]
        if status not in STATUSES:
            raise ValueError("行动项状态无效")
        item["status"] = status
    _save(path, items)
    return item


def rename_speaker_references(
    path: Path, renames: Mapping[str, str]
) -> list[dict[str, Any]]:
    """同步已保存行动项中的发言人引用和同名负责人。"""
    items = list_items(path)
    changed = False
    for item in items:
        for field in ("speaker", "assignee"):
            value = item.get(field)
            if isinstance(value, str) and value in renames:
                new_name = renames[value]
                if new_name != value:
                    item[field] = new_name
                    changed = True
    if changed:
        _save(path, items)
    return items


def reanchor_items(
    path: Path,
    segments: list[dict[str, Any]],
    anchors: Any,
) -> list[dict[str, Any]]:
    """根据当前已保存的转写片段更新行动项锚点。"""
    if not isinstance(anchors, list):
        raise TypeError("行动项锚点列表无效")

    items = list_items(path)
    by_id = {item.get("id"): item for item in items}
    seen: set[str] = set()
    updates: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for anchor in anchors:
        if not isinstance(anchor, dict) or set(anchor) != {
            "id", "segment_index", "char_start", "char_end"
        }:
            raise ValueError("行动项锚点字段无效")
        item_id = anchor["id"]
        segment_index = anchor["segment_index"]
        char_start = anchor["char_start"]
        char_end = anchor["char_end"]
        if not isinstance(item_id, str) or not item_id or item_id in seen:
            raise ValueError("行动项锚点编号无效")
        seen.add(item_id)
        if item_id not in by_id:
            raise ValueError("找不到该行动项，请刷新后重试")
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
            raise ValueError("原文字符位置已失效，请刷新后重试")
        source_text = segment_text[char_start:char_end]
        if source_text != by_id[item_id].get("source_text"):
            raise ValueError("原文锚点必须与行动项保存的原文摘录一致")
        start = _timestamp(segment.get("start", 0), "开始时间")
        end = _timestamp(segment.get("end", start), "结束时间")
        if end < start:
            raise ValueError("原文片段的结束时间不能早于开始时间")
        updates.append((by_id[item_id], {
            "segment_index": segment_index,
            "char_start": char_start,
            "char_end": char_end,
            "source_text": source_text,
            "segment_text": segment_text,
            "speaker": _text(segment.get("speaker") or "", "发言人", limit=100),
            "start": start,
            "end": end,
        }))

    for item, fields in updates:
        item.update(fields)
    if updates:
        _save(path, items)
    return [item for item, _ in updates]


def delete_item(path: Path, item_id: str) -> dict[str, Any]:
    """删除行动项并返回被删除的记录。"""
    items = list_items(path)
    item = next((row for row in items if row.get("id") == item_id), None)
    if item is None:
        raise ValueError("找不到该行动项，请刷新后重试")
    items.remove(item)
    _save(path, items)
    return item


def filter_items(
    items: list[dict[str, Any]],
    status: str | None = None,
    assignee: str | None = None,
    due_date: str | None = None,
) -> list[dict[str, Any]]:
    """按状态、负责人和截止日期筛选行动项。"""
    if status not in {None, "all", ""} and status not in STATUSES:
        raise ValueError("行动项状态筛选条件无效")
    if assignee not in {None, "all"}:
        assignee = _text(assignee, "负责人筛选条件", limit=100)
    if due_date not in {None, "all"}:
        due_date = _due_date(due_date)

    return [
        item
        for item in items
        if (status in {None, "all", ""} or item.get("status") == status)
        and (assignee in {None, "all"} or item.get("assignee", "") == assignee)
        and (due_date in {None, "all"} or item.get("due_date", "") == due_date)
    ]


def render_markdown(items: list[dict[str, Any]]) -> str:
    """将行动项渲染为适合会后分发的 Markdown 清单。"""
    lines = ["# 会议行动项", ""]
    for item in items:
        checked = "x" if item.get("status") == "done" else " "
        owner = item.get("assignee") or "未分配"
        due = item.get("due_date") or "未设置"
        speaker = item.get("speaker") or "未标注"
        lines.append(f"- [{checked}] {item.get('text', '')}")
        lines.append(
            f"  - 负责人：{owner}；截止日期：{due}；原文：{speaker} "
            f"{_time(item.get('start'))}–{_time(item.get('end'))}"
        )
        lines.append(f"  - 转写片段 {int(item.get('segment_index', 0)) + 1}：{item.get('source_text', '')}")
    if len(lines) == 2:
        lines.append("暂无行动项。")
    return "\n".join(lines) + "\n"


def render_csv(items: list[dict[str, Any]]) -> str:
    """将行动项导出为 Excel 可打开的 UTF-8 CSV。"""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["行动项", "负责人", "截止日期", "状态", "发言人", "开始时间", "结束时间", "转写片段", "原文片段"])
    for item in items:
        writer.writerow(
            [
                item.get("text", ""),
                item.get("assignee", ""),
                item.get("due_date", ""),
                "已完成" if item.get("status") == "done" else "未完成",
                item.get("speaker", ""),
                _time(item.get("start")),
                _time(item.get("end")),
                int(item.get("segment_index", 0)) + 1,
                item.get("source_text", ""),
            ]
        )
    return "\ufeff" + output.getvalue()


def _save(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix="action-items-", delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(items, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
        os.replace(temporary_path, path)
    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def _text(value: Any, label: str, *, required: bool = False, limit: int = 100) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label}必须是文字")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{label}不能为空")
    if len(value) > limit:
        raise ValueError(f"{label}不能超过 {limit} 个字符")
    return value


def _due_date(value: Any) -> str:
    value = _text(value, "截止日期", limit=10)
    if value:
        try:
            date.fromisoformat(value)
        except ValueError as error:
            raise ValueError("截止日期请使用 YYYY-MM-DD 格式") from error
        if len(value) != 10:
            raise ValueError("截止日期请使用 YYYY-MM-DD 格式")
    return value


def _timestamp(value: Any, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise TypeError(f"原文片段{label}无效")
    number = float(value)
    if number < 0 or not math.isfinite(number):
        raise ValueError(f"原文片段{label}无效")
    return number


def _time(value: Any) -> str:
    try:
        total = max(0, round(float(value or 0)))
    except (TypeError, ValueError):
        total = 0
    minutes, seconds = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"
