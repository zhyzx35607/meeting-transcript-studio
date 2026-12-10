"""行动项筛选和删除的持久化验证。"""

from pathlib import Path

import pytest

from meeting_transcript_studio.action_items import (
    create_item,
    delete_item,
    filter_items,
    list_items,
    update_item,
)


def test_filter_by_owner_status_and_due_date_then_delete(tmp_path: Path) -> None:
    path = tmp_path / "action_items.json"
    segments = [
        {"start": 12, "end": 15, "text": "提交预算方案", "speaker": "主持人"},
        {"start": 18, "end": 20, "text": "复核预算方案", "speaker": "财务"},
    ]
    first = create_item(path, segments, 0, assignee="小王", due_date="2026-12-11")
    second = create_item(path, segments, 1, assignee="小王", due_date="2026-12-12")
    update_item(path, first["id"], {"status": "done"})
    items = list_items(path)

    assert [item["id"] for item in filter_items(items, "done", "小王", "2026-12-11")] == [
        first["id"]
    ]
    assert [item["id"] for item in filter_items(items, assignee="小王", due_date="2026-12-12")] == [
        second["id"]
    ]
    assert delete_item(path, first["id"])["id"] == first["id"]
    assert [item["id"] for item in list_items(path)] == [second["id"]]
    with pytest.raises(ValueError, match="找不到该行动项"):
        delete_item(path, first["id"])
