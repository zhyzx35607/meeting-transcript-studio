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


def test_candidate_keeps_unstated_owner_and_relative_deadline_empty() -> None:
    text = "普通发言人提到要在周五前更新议程。"

    candidate = extract_candidates([{"text": text, "speaker": "普通发言人"}])[0]

    assert candidate["text"] == candidate["source_text"] == text
    assert (candidate["char_start"], candidate["char_end"]) == (0, len(text))
    assert candidate["assignee"] == candidate["due_date"] == ""


@pytest.mark.parametrize("text", ["请整理会议纪要。", "需要整理会议材料。"])
def test_candidate_does_not_treat_request_words_as_assignees(text: str) -> None:
    candidate = extract_candidates([{"text": text}])[0]

    assert candidate["assignee"] == ""


def test_candidate_only_extracts_dates_with_explicit_deadline_context() -> None:
    candidates = extract_candidates(
        [
            {"text": "2026年12月20日开会讨论后，李华负责整理纪要。"},
            {"text": "王敏负责在2026年12月20日前提交预算方案。"},
        ]
    )

    assert [candidate["due_date"] for candidate in candidates] == ["", "2026-12-20"]
    assert [candidate["assignee"] for candidate in candidates] == ["李华", "王敏"]


@pytest.mark.parametrize(
    ("text", "assignee"),
    [
        ("We will prepare the agenda.", ""),
        ("It will review the plan.", ""),
        ("Alice will prepare the agenda.", "Alice"),
    ],
)
def test_candidate_english_owner_requires_a_name_subject(text: str, assignee: str) -> None:
    candidate = extract_candidates([{"text": text}])[0]

    assert candidate["assignee"] == assignee


@pytest.mark.parametrize(
    "metadata",
    [{}, {"assignee": "", "due_date": ""}, {"assignee": None, "due_date": None}],
)
def test_markdown_marks_missing_owner_and_deadline_as_unspecified(metadata: dict) -> None:
    markdown = render_markdown([{"text": "整理会议纪要。", **metadata}])

    assert "负责人：未指定；截止日期：未指定" in markdown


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


def test_invalid_create_does_not_partially_write_action_items(tmp_path: Path) -> None:
    """创建请求的任何原文校验失败时都保留原有清单。"""
    path = tmp_path / "action_items.json"
    segments = [
        {"start": 4, "end": 8, "text": "先完成预算方案并通知项目组。", "speaker": "甲"},
    ]
    existing = create_item(path, segments, 0, selected_text="完成预算方案", source_text="预算方案")
    saved_before = path.read_bytes()

    with pytest.raises(ValueError, match="原文摘录必须来自所选转写片段"):
        create_item(
            path,
            segments,
            0,
            selected_text="通知项目组",
            source_text="不存在的原文",
        )

    assert path.read_bytes() == saved_before
    assert list_items(path) == [existing]


def test_create_item_accepts_exact_source_anchor_for_repeated_quote(tmp_path: Path) -> None:
    path = tmp_path / "action_items.json"
    source_text = "完成预算，补充预算，再次完成预算。"
    start = source_text.rindex("完成预算")
    item = create_item(
        path,
        [{"start": 12.5, "end": 17.0, "text": source_text, "speaker": "李华"}],
        0,
        selected_text="再次完成预算",
        source_text="完成预算",
        char_start=start,
        char_end=start + len("完成预算"),
    )

    assert (item["char_start"], item["char_end"]) == (
        start,
        start + len("完成预算"),
    )
    assert item["source_text"] == source_text[item["char_start"]:item["char_end"]]
    assert item["start"] == 12.5


def test_create_item_rejects_incomplete_source_anchor_without_saving(tmp_path: Path) -> None:
    path = tmp_path / "action_items.json"
    segments = [{"start": 1, "end": 2, "text": "整理会议纪要。", "speaker": "甲"}]

    with pytest.raises(TypeError, match="原文字符位置无效"):
        create_item(path, segments, 0, source_text="整理会议纪要", char_start=0)

    assert list_items(path) == []


def test_create_item_requires_anchor_when_source_quote_is_repeated(tmp_path: Path) -> None:
    path = tmp_path / "action_items.json"
    segments = [{"start": 1, "end": 2, "text": "复核预算并提交预算。", "speaker": "甲"}]

    with pytest.raises(ValueError, match="原文摘录出现多次"):
        create_item(path, segments, 0, source_text="预算")

    quote_start = segments[0]["text"].rindex("预算")
    item = create_item(
        path,
        segments,
        0,
        source_text="预算",
        char_start=quote_start,
        char_end=quote_start + len("预算"),
    )
    assert (item["char_start"], item["char_end"]) == (
        quote_start,
        quote_start + len("预算"),
    )


@pytest.mark.parametrize(
    ("text", "assignee"),
    [
        ("会后整理会议纪要。", ""),
        ("请尽快整理会议纪要。", ""),
        ("我们需要整理会议纪要。", ""),
        ("请在周五前整理会议纪要。", ""),
        ("明天提交预算方案。", ""),
        ("下周一整理会议材料。", ""),
        ("大家确认预算。", ""),
        ("你们整理会议材料。", ""),
        ("请大家明天提交预算方案。", ""),
        ("明天上午整理会议纪要。", ""),
        ("会前确认预算。", ""),
        ("明天大家提交预算方案。", ""),
        ("需要尽快整理会议材料。", ""),
        ("请及时确认预算。", ""),
        ("于敏整理会议纪要。", "于敏"),
        ("请于敏确认预算。", "于敏"),
        ("会后由张三负责整理会议纪要。", "张三"),
        ("会前由李华确认预算。", "李华"),
    ],
)
def test_candidate_assignee_distinguishes_grammar_from_named_owners(
    text: str, assignee: str
) -> None:
    candidate = extract_candidates([{"text": text, "speaker": "主持人"}])[0]

    assert candidate["assignee"] == assignee
