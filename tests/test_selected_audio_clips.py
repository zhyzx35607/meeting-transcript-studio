"""高信号选段时间映射覆盖。"""

from __future__ import annotations

import math

import pytest

from meeting_transcript_studio.selected_audio_clips import (
    SelectedAudioClipError,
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
    assert note.index("下周安排") < note.index("试点决定")
    assert "原始时间范围：00:00:08.000–00:00:09.250" in note
    assert "实际截取边界：00:00:07.000–00:00:09.750" in note
    assert "丙：下周确认结果" in note and "甲：先做小范围试点" in note


@pytest.mark.parametrize(
    ("start", "end"),
    [(-0.1, 1.0), (1.0, 1.0), (math.nan, 2.0), (1.0, math.inf)],
)
def test_invalid_selected_segment_timestamps_are_rejected(start: float, end: float) -> None:
    with pytest.raises(SelectedAudioClipError):
        map_selected_segments([{"start": start, "end": end}], [0], duration=10.0)


def test_padding_does_not_make_a_segment_beyond_source_duration_selectable() -> None:
    with pytest.raises(SelectedAudioClipError, match="超出源音频范围"):
        map_selected_segments(
            [{"start": 12.0, "end": 14.0}],
            [0],
            duration=10.0,
            before_seconds=5.0,
        )


def test_duplicate_selected_indices_and_excessive_padding_are_rejected() -> None:
    segments = [{"start": 1.0, "end": 2.0}]
    with pytest.raises(SelectedAudioClipError, match="不能重复选择"):
        map_selected_segments(segments, [0, 0], duration=10.0)
    with pytest.raises(SelectedAudioClipError, match="留白须为"):
        map_selected_segments(segments, [0], duration=10.0, after_seconds=5.01)
