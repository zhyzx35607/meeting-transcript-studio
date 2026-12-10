"""会议章节标记的核心功能检查。"""

import pytest

from meeting_transcript_studio.chapter_markers import (
    add_marker,
    delete_marker,
    render_markdown,
    update_marker,
    validate_markers,
)


def test_marker_changes_sort_by_time_and_export_chinese_markdown() -> None:
    markers = add_marker([], "发布计划", 3661.8, duration=7200)
    release_id = markers[0]["id"]
    markers = add_marker(markers, "预算讨论", 120, duration=7200)
    markers = update_marker(markers, release_id, title="上线计划", timestamp=3600, duration=7200)

    assert [(marker["title"], marker["time"]) for marker in markers] == [
        ("预算讨论", 120.0),
        ("上线计划", 3600.0),
    ]
    assert render_markdown(markers) == (
        "# 会议章节目录\n\n- 00:02:00 预算讨论\n- 01:00:00 上线计划\n"
    )

    assert delete_marker(markers, markers[0]["id"]) == [markers[1]]


def test_marker_validation_rejects_invalid_time_and_empty_title() -> None:
    with pytest.raises(ValueError, match="超出录音长度"):
        validate_markers([{"id": "one", "title": "预算", "time": 121}], duration=120)
    with pytest.raises(ValueError, match="标题不能为空"):
        add_marker([], "  ", 0)
    with pytest.raises(ValueError, match="不能包含换行"):
        add_marker([], "预算讨论\n- 伪造章节", 0)
