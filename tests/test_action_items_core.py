"""行动项筛选和删除的持久化验证。"""

from pathlib import Path

import pytest

from meeting_transcript_studio.action_items import (
    create_item,
    delete_item,
    extract_candidates,
    filter_items,
    list_items,
    reanchor_items,
    rename_speaker_references,
    render_csv,
    render_markdown,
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


def test_candidate_assignee_uses_commitment_speaker_and_explicit_owner() -> None:
    candidates = extract_candidates(
        [
            {"text": "我来负责整理纪要。", "speaker": "李华"},
            {"text": "我会负责整理纪要。", "speaker": "王华"},
            {"text": "我们会负责整理纪要。", "speaker": "主持人"},
            {"text": "由张三跟进客户。", "speaker": "主持人"},
            {"text": "请王Tom负责确认预算。", "speaker": "主持人"},
            {"text": "普通发言人提到要更新议程。", "speaker": "普通发言人"},
            {"text": "我们会负责准备议程。"},
        ]
    )

    assert [candidate["assignee"] for candidate in candidates] == [
        "李华", "王华", "主持人", "张三", "王Tom", "", ""
    ]


def test_candidate_extraction_rejects_negated_and_completed_actions() -> None:
    candidates = extract_candidates(
        [
            {"text": "不需要提交预算方案。"},
            {"text": "预算方案已经完成了。"},
            {"text": "预算已完成，接下来还需要整理会议纪要。"},
        ]
    )

    assert [candidate["text"] for candidate in candidates] == [
        "预算已完成，接下来还需要整理会议纪要。"
    ]


def test_rename_speaker_references_updates_saved_action_items(tmp_path: Path) -> None:
    path = tmp_path / "action_items.json"
    segments = [
        {"start": 1, "end": 2, "text": "我来整理纪要。", "speaker": "说话人 1"},
        {"start": 3, "end": 4, "text": "小王负责跟进。", "speaker": "说话人 2"},
    ]
    first = create_item(path, segments, 0, assignee="说话人 1")
    second = create_item(path, segments, 1, assignee="小王")

    renamed = rename_speaker_references(path, {"说话人 1": "李华", "说话人 2": "主持人"})

    assert renamed[0]["speaker"] == renamed[0]["assignee"] == "李华"
    assert renamed[1]["speaker"] == "主持人"
    assert renamed[1]["assignee"] == "小王"
    assert list_items(path) == renamed
    assert list_items(path)[0]["id"] == first["id"]
    assert list_items(path)[1]["id"] == second["id"]
    assert "负责人：李华" in render_markdown(renamed)
    assert "原文：主持人" in render_markdown(renamed)
    assert "李华" in render_csv(renamed)
    assert "主持人" in render_csv(renamed)

    candidate = extract_candidates(
        [{"text": "我会负责整理纪要。", "speaker": "李华"}]
    )[0]
    assert candidate["assignee"] == "李华"


def test_reanchor_rejects_mismatched_quote_without_partial_save(tmp_path: Path) -> None:
    path = tmp_path / "action_items.json"
    original = [
        {"start": 4, "end": 8, "text": "先完成预算方案并通知项目组。", "speaker": "甲"},
        {"start": 10, "end": 12, "text": "会后整理会议纪要。", "speaker": "乙"},
    ]
    first = create_item(path, original, 0, source_text="预算方案")
    second = create_item(path, original, 1, source_text="整理会议纪要")
    saved_before = path.read_text(encoding="utf-8")

    updated_segments = [
        {"start": 4, "end": 6, "text": "先完成预算方案", "speaker": "甲"},
        {"start": 6, "end": 8, "text": "并通知项目组。", "speaker": "甲"},
        original[1],
    ]
    with pytest.raises(ValueError, match="原文锚点必须与行动项保存的原文摘录一致"):
        reanchor_items(
            path,
            updated_segments,
            [
                {"id": first["id"], "segment_index": 0, "char_start": 3, "char_end": 7},
                {"id": second["id"], "segment_index": 2, "char_start": 2, "char_end": 7},
            ],
        )

    assert path.read_text(encoding="utf-8") == saved_before
    assert list_items(path) == [first, second]
