"""Contract tests for exporting selected transcript segments."""

import copy
import csv
import io

import pytest

from meeting_transcript_studio.transcript_segment_export import render_selected_segments

SEGMENTS = [
    {"start": 1.25, "end": 3.5, "speaker": "李伟", "text": "  请周五前提交结果。  "},
    {"start": 10, "end": 12.5, "speaker": None, "text": "补充说明。"},
    {"start": 63.25, "end": 68.5, "speaker": "林然", "text": "确定发布计划。  "},
]


def test_render_selected_segments_markdown_preserves_source_text_and_source_order() -> None:
    content = render_selected_segments(SEGMENTS, [2, 0], "markdown")

    assert content == (
        "# 选中片段\n\n"
        "**00:00:01:250–00:00:03:500** 李伟：  请周五前提交结果。  \n\n"
        "**00:01:03:250–00:01:08:500** 林然：确定发布计划。  \n"
    )
    assert "补充说明。" not in content


@pytest.mark.parametrize("text", ["  第一行。\n第二行。\t\n  ", "第一行。\r\n第二行。\r\n"])
def test_render_selected_segments_markdown_preserves_original_line_endings(text: str) -> None:
    content = render_selected_segments(
        [{"start": 0, "end": 1, "speaker": "李伟", "text": text}],
        [0],
        "markdown",
    )

    assert content == f"# 选中片段\n\n**00:00:00:000–00:00:01:000** 李伟：{text}\n"


def test_render_selected_segments_csv_has_header_and_round_trips_quoted_fields() -> None:
    segment = {
        "start": 2,
        "end": 4.125,
        "speaker": '发言人,"甲"\n第二行',
        "text": '原文,含逗号；包含 "引号"。\n第二行仍是原文。',
    }

    content = render_selected_segments([segment], [0], "csv")

    rows = list(csv.reader(io.StringIO(content, newline="")))
    assert rows == [
        ["start", "end", "speaker", "text"],
        ["00:00:02:000", "00:00:04:125", segment["speaker"], segment["text"]],
    ]
    assert '"发言人,""甲""\n第二行"' in content
    assert '"原文,含逗号；包含 ""引号""。\n第二行仍是原文。"' in content


@pytest.mark.parametrize("line_ending", ["\r", "\n", "\r\n"])
@pytest.mark.parametrize("field_name", ["speaker", "text"])
def test_render_selected_segments_csv_preserves_original_line_endings(
    field_name: str,
    line_ending: str,
) -> None:
    segment = {"start": 0, "end": 1, "speaker": "李伟", "text": "原文。"}
    segment[field_name] = f"第一行{line_ending}第二行"

    content = render_selected_segments([segment], [0], "csv")

    assert list(csv.reader(io.StringIO(content, newline=""))) == [
        ["start", "end", "speaker", "text"],
        ["00:00:00:000", "00:00:01:000", segment["speaker"], segment["text"]],
    ]


@pytest.mark.parametrize("speaker_fields", [{}, {"speaker": None}, {"speaker": ""}, {"speaker": "  "}])
@pytest.mark.parametrize("format_name", ["md", "csv"])
def test_render_selected_segments_falls_back_to_unlabelled(
    speaker_fields: dict[str, object],
    format_name: str,
) -> None:
    content = render_selected_segments(
        [{"start": 0, "end": 1, "text": "无发言人。", **speaker_fields}],
        [0],
        format_name,
    )

    if format_name == "csv":
        assert list(csv.reader(io.StringIO(content, newline="")))[1][2:] == ["未标注", "无发言人。"]
    else:
        assert "未标注：无发言人。" in content


@pytest.mark.parametrize("format_name", ["markdown", "csv"])
@pytest.mark.parametrize(
    ("indexes", "expected_indexes"),
    [([2, 1], [1, 2]), ([2, 0], [0, 2]), ([2, 0, 2, 0], [0, 2])],
)
def test_render_selected_segments_preserves_source_order_and_deduplicates_indexes(
    format_name: str,
    indexes: list[int],
    expected_indexes: list[int],
) -> None:
    segments = list(reversed(SEGMENTS))

    content = render_selected_segments(segments, indexes, format_name)

    positions = [content.index(segments[index]["text"]) for index in expected_indexes]
    assert positions == sorted(positions)
    for index, segment in enumerate(segments):
        assert content.count(segment["text"]) == (1 if index in expected_indexes else 0)


@pytest.mark.parametrize("indexes", [[-1], [3], [True], ["1"]])
def test_render_selected_segments_rejects_invalid_indexes(indexes: list[object]) -> None:
    with pytest.raises(ValueError, match="片段索引"):
        render_selected_segments(SEGMENTS, indexes, "markdown")


def test_render_selected_segments_rejects_unsupported_format() -> None:
    with pytest.raises(ValueError, match="不支持"):
        render_selected_segments(SEGMENTS, [0], "html")


@pytest.mark.parametrize("timestamp", [10**400, 1e308])
def test_render_selected_segments_rejects_timestamps_that_overflow_formatting(
    timestamp: object,
) -> None:
    with pytest.raises(ValueError, match="无效的片段时间戳"):
        render_selected_segments(
            [{"start": timestamp, "end": 1, "text": "时间戳过大。"}],
            [0],
            "markdown",
        )


@pytest.mark.parametrize("format_name", ["markdown", "csv"])
def test_render_selected_segments_does_not_mutate_source(
    format_name: str,
) -> None:
    segments = copy.deepcopy(SEGMENTS)
    original = copy.deepcopy(segments)

    render_selected_segments(segments, [2, 0, 2], format_name)

    assert segments == original
