"""行动项核心流程的精简冒烟测试。"""

from pathlib import Path

from meeting_transcript_studio.action_items import (
    create_item,
    extract_candidates,
    list_items,
    render_markdown,
    update_item,
)


def test_extract_save_edit_and_export_keeps_source_timestamp(tmp_path: Path) -> None:
    segments = [
        {
            "start": 37.5,
            "end": 42.0,
            "text": "王敏负责在2026年12月20日前提交预算方案。",
            "speaker": "主持人",
        }
    ]
    candidates = extract_candidates(segments)

    assert candidates == [
        {
            "segment_index": 0,
            "text": segments[0]["text"],
            "source_text": segments[0]["text"],
            "char_start": 0,
            "char_end": len(segments[0]["text"]),
            "assignee": "王敏",
            "due_date": "2026-12-20",
        }
    ]

    path = tmp_path / "action_items.json"
    item = create_item(
        path,
        segments,
        candidates[0]["segment_index"],
        assignee=candidates[0]["assignee"],
        due_date=candidates[0]["due_date"],
        selected_text="提交预算方案",
        source_text=segments[0]["text"],
        char_start=candidates[0]["char_start"],
        char_end=candidates[0]["char_end"],
    )
    update_item(path, item["id"], {"assignee": "李华", "status": "done"})

    saved = list_items(path)
    assert saved[0]["assignee"] == "李华"
    assert saved[0]["status"] == "done"
    assert (saved[0]["start"], saved[0]["end"]) == (37.5, 42.0)
    markdown = render_markdown(saved)
    assert "- [x] 提交预算方案" in markdown
    assert "负责人：李华；截止日期：2026-12-20" in markdown
    assert "00:00:38–00:00:42" in markdown
    assert segments[0]["text"] in markdown
