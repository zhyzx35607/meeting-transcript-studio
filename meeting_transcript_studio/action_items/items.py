"""待办的本地 JSON 存储和 Markdown/CSV 导出。"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import tempfile
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

STATUSES = {"open", "done"}


def list_items(path: Path) -> list[dict[str, Any]]:
    """读取待办文件；文件尚不存在时返回空列表。"""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("已保存的待办清单格式无效")
    return value


def clear_items(path: Path) -> None:
    """清空与旧会议关联的待办。"""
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
) -> dict[str, Any]:
    """从一条原始转写片段创建待办，并记录片段和字符位置。"""
    if not isinstance(segment_index, int) or isinstance(segment_index, bool):
        raise TypeError("原文片段位置无效")
    if segment_index < 0 or segment_index >= len(segments):
        raise ValueError("原文片段位置已失效，请刷新后重试")
    segment = segments[segment_index]
    segment_text = segment.get("text")
    if not isinstance(segment_text, str) or not segment_text.strip():
        raise ValueError("所选原文没有可用文字")
    if selected_text is not None and not isinstance(selected_text, str):
        raise TypeError("待办内容必须是文字")
    if source_text is not None and not isinstance(source_text, str):
        raise TypeError("原文摘录必须是文字")
    task_text = _text(
        selected_text if selected_text is not None else segment_text,
        "待办内容",
        required=True,
        limit=1000,
    )
    source_quote = (source_text if source_text is not None else task_text).strip()
    if not source_quote:
        raise ValueError("请选择转写原文作为摘录")
    char_start = segment_text.find(source_quote)
    if char_start < 0:
        raise ValueError("原文摘录必须来自所选转写片段")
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
        "char_end": char_start + len(source_quote),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    items = list_items(path)
    items.append(item)
    _save(path, items)
    return item


def update_item(path: Path, item_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    """编辑待办文字、负责人、截止日期或完成状态。"""
    allowed = {"text", "assignee", "due_date", "status"}
    if not isinstance(fields, dict) or not fields or set(fields) - allowed:
        raise ValueError("待办编辑字段无效")
    items = list_items(path)
    item = next((row for row in items if row.get("id") == item_id), None)
    if item is None:
        raise ValueError("找不到该待办，请刷新后重试")
    if "text" in fields:
        item["text"] = _text(fields["text"], "待办内容", required=True, limit=1000)
    if "assignee" in fields:
        item["assignee"] = _text(fields["assignee"], "负责人", limit=100)
    if "due_date" in fields:
        item["due_date"] = _due_date(fields["due_date"])
    if "status" in fields:
        status = fields["status"]
        if status not in STATUSES:
            raise ValueError("待办状态无效")
        item["status"] = status
    _save(path, items)
    return item


def filter_items(items: list[dict[str, Any]], status: str | None = None) -> list[dict[str, Any]]:
    """按全部、未完成或已完成筛选待办。"""
    if status in {None, "all", ""}:
        return list(items)
    if status not in STATUSES:
        raise ValueError("待办状态筛选条件无效")
    return [item for item in items if item.get("status") == status]


def render_markdown(items: list[dict[str, Any]]) -> str:
    """将待办渲染为适合会后分发的 Markdown 清单。"""
    lines = ["# 会议待办", ""]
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
        lines.append("暂无待办。")
    return "\n".join(lines) + "\n"


def render_csv(items: list[dict[str, Any]]) -> str:
    """将待办导出为 Excel 可打开的 UTF-8 CSV。"""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["待办", "负责人", "截止日期", "状态", "发言人", "开始时间", "结束时间", "转写片段", "原文片段"])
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
