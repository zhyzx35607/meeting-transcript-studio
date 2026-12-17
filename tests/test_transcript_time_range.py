"""转写时间范围筛选和导出的核心行为。"""

import pytest

from meeting_transcript_studio.exporters import render_export
from meeting_transcript_studio.transcript_time_range import filter_segments_by_time_range


def test_filter_includes_segments_intersecting_closed_range_in_input_order() -> None:
    segments = [
        {"start": 8, "end": 10, "text": "范围之后。"},
        {"start": 1, "end": 3, "text": "左边界相交。"},
        {"start": 2.5, "end": 5, "text": "范围内。"},
        {"start": 5, "end": 6, "text": "右边界相交。"},
        {"start": 0, "end": 1.99, "text": "范围之前。"},
    ]

    selected = filter_segments_by_time_range(segments, 2, 5)

    assert selected == [segments[1], segments[2], segments[3]]
    assert selected[0] is segments[1]


def test_render_time_range_export_keeps_timestamps_speakers_and_unlabelled_text() -> None:
    selected = [
        {
            "start": 63.25,
            "end": 68.5,
            "speaker": " 林然（产品） ",
            "text": "  确认新版本周五发布。  ",
        },
        {"start": 70, "end": 71.125, "speaker": None, "text": "补充说明。"},
    ]

    assert render_export(filter_segments_by_time_range(selected, 63.25, 71.125), "txt") == (
        "[00:01:03:250–00:01:08:500] 林然（产品）：确认新版本周五发布。\n"
        "[00:01:10:000–00:01:11:125] 未标注：补充说明。\n"
    )


@pytest.mark.parametrize(
    ("start", "end", "error"),
    [
        (-1, 2, ValueError),
        (1, 0, ValueError),
        (float("nan"), 2, ValueError),
        (0, float("inf"), ValueError),
        (True, 2, TypeError),
        (0, "2", TypeError),
    ],
)
def test_filter_rejects_invalid_time_ranges(
    start: object, end: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        filter_segments_by_time_range([], start, end)  # type: ignore[arg-type]


def test_filter_ignores_segments_without_a_valid_ordered_timestamp_range() -> None:
    segments = [
        {"start": 1, "end": 3, "text": "有效片段。"},
        {"start": "1", "end": 3, "text": "字符串时间。"},
        {"start": 4, "end": 3, "text": "逆序时间。"},
        {"start": 1, "end": float("nan"), "text": "无穷时间。"},
        {"start": 1, "text": "缺少结束时间。"},
    ]

    assert filter_segments_by_time_range(segments, 0, 5) == [segments[0]]
