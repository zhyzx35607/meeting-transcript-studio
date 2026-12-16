"""高信号选段时间映射覆盖。"""

from __future__ import annotations

from meeting_transcript_studio.selected_audio_clips import (
    map_selected_segments,
    render_selected_note,
)


def test_non_contiguous_selection_keeps_user_order_and_original_ranges() -> None:
    segments = [
        {"start": 0.25, "end": 1.5, "speaker": "甲", "text": "先做小范围试点"},
        {"start": 2.0, "end": 3.0, "speaker": "乙", "text": "补充背景"},
        {"start": 8.0, "end": 9.25, "speaker": "丙", "text": "下周确认结果"},
    ]
    clips = map_selected_segments(
        segments,
        [2, 0],
        duration=10,
        before_seconds=1,
        after_seconds=0.5,
        titles=["下周安排", "试点决定"],
    )

    assert [(clip.segment_indices, clip.start, clip.end) for clip in clips] == [
        ((2,), 7.0, 9.75),
        ((0,), 0.0, 2.0),
    ]
    note = render_selected_note("团队会议.wav", clips)
    assert note.index("### 1. 试点决定") < note.index("### 2. 下周安排")
    assert (
        "### 1. 试点决定\n"
        "- 原始时间范围：00:00:00.250–00:00:01.500\n"
        "- 实际截取边界：00:00:00.000–00:00:02.000\n"
        "- [00:00:00.250–00:00:01.500] 甲：先做小范围试点"
    ) in note
    assert (
        "### 2. 下周安排\n"
        "- 原始时间范围：00:00:08.000–00:00:09.250\n"
        "- 实际截取边界：00:00:07.000–00:00:09.750\n"
        "- [00:00:08.000–00:00:09.250] 丙：下周确认结果"
    ) in note


def test_markdown_sort_is_stable_for_clips_with_identical_time_ranges() -> None:
    segments = [
        {"start": 1.0, "end": 2.0, "speaker": "甲", "text": "第一段原文"},
        {"start": 1.0, "end": 2.0, "speaker": "乙", "text": "第二段原文"},
    ]
    clips = map_selected_segments(
        segments,
        [1, 0],
        duration=3,
        titles=["用户先选", "用户后选"],
    )

    note = render_selected_note("团队会议.wav", clips)

    assert note.index("### 1. 用户先选") < note.index("### 2. 用户后选")
    assert "### 1. 用户先选\n- 原始时间范围：00:00:01.000–00:00:02.000\n- 实际截取边界：00:00:01.000–00:00:02.000\n- [00:00:01.000–00:00:02.000] 乙：第二段原文" in note
    assert "### 2. 用户后选\n- 原始时间范围：00:00:01.000–00:00:02.000\n- 实际截取边界：00:00:01.000–00:00:02.000\n- [00:00:01.000–00:00:02.000] 甲：第一段原文" in note
