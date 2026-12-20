import pytest

from meeting_transcript_studio.transcript_search import search_meetings, search_transcript


def test_search_returns_matches_with_source_location_and_context() -> None:
    segments = [
        {"start": 2.5, "end": 7.0, "speaker": "林然", "text": "林然介绍新产品。随后，林然确认上线时间。"},
        {"start": 8.0, "end": 9.0, "speaker": "周宁", "text": "会议结束。"},
    ]

    result = search_transcript(segments, "林然", context_chars=4)

    assert result["count"] == 2
    first, second = result["results"]
    assert (first["segment_index"], first["start"], first["end"], first["speaker"]) == (
        0,
        2.5,
        7.0,
        "林然",
    )
    assert first["context"] == "⟦林然⟧介绍新产…"
    assert second["context"] == "…。随后，⟦林然⟧确认上线…"
    assert first["id"] != second["id"]
    assert first["timestamp_available"] is True
    assert first["timestamp_message"] == ""


def test_search_is_case_insensitive_and_preserves_original_match() -> None:
    result = search_transcript([{"text": "Die Straße ist breit."}], "STRASSE")

    assert result["count"] == 1
    assert result["results"][0]["match"] == "Straße"
    assert result["results"][0]["context"] == "Die ⟦Straße⟧ ist breit."


def test_empty_or_unmatched_query_has_no_results() -> None:
    segments = [{"text": "只保存已校对的会议原文。"}]

    assert search_transcript(segments, "") == {"query": "", "count": 0, "results": []}
    assert search_transcript(segments, "", speaker="   ") == {
        "query": "", "count": 0, "results": []
    }
    assert search_transcript(segments, "不存在") == {
        "query": "不存在",
        "count": 0,
        "results": [],
        "message": "没有找到匹配内容。",
    }


@pytest.mark.parametrize("query", ["Aurora", ""])
def test_search_filters_by_speaker_and_unlabeled_without_renumbering_segments(
    query: str,
) -> None:
    segments = [
        {"speaker": "周宁", "text": "讨论 Aurora。"},
        {"speaker": " 林然 ", "text": "讨论 Aurora。"},
        {"speaker": None, "text": "讨论 Aurora。"},
        {"speaker": "", "text": "讨论 Aurora。"},
        {"speaker": "   ", "text": "讨论 Aurora。"},
    ]

    by_speaker = search_transcript(segments, query, speaker=" 林然 ")
    assert by_speaker["count"] == 1
    assert by_speaker["results"][0]["segment_index"] == 1

    unlabeled = search_transcript(segments, query, unlabeled=True)
    assert unlabeled["count"] == 3
    assert [hit["segment_index"] for hit in unlabeled["results"]] == [2, 3, 4]

    if not query:
        for hit in [*by_speaker["results"], *unlabeled["results"]]:
            assert hit["match"] == hit["text"] == hit["context"] == "讨论 Aurora。"
            assert hit["match_start"] == 0
            assert hit["match_end"] == len(hit["text"])
            assert hit["occurrence"] == 1
            assert hit["timestamp_available"] is False

    no_match = search_transcript(segments, query, speaker="未参会")
    assert no_match["count"] == 0
    assert no_match["message"] == "没有找到匹配内容。"


def test_empty_query_can_return_an_empty_unlabeled_segment() -> None:
    result = search_transcript(
        [{"start": 2, "end": 1, "text": ""}], "", unlabeled=True
    )

    assert result["count"] == 1
    hit = result["results"][0]
    assert hit["segment_index"] == 0
    assert hit["start"] == 2
    assert hit["end"] is None
    assert hit["match"] == hit["context"] == ""
    assert hit["match_start"] == hit["match_end"] == 0
    assert hit["timestamp_available"] is True


@pytest.mark.parametrize(
    "timestamps",
    [
        {},
        {"start": None, "end": None},
        {"start": "0", "end": "2"},
        {"start": False, "end": True},
        {"start": -1, "end": -0.5},
        {"start": float("nan"), "end": float("nan")},
        {"start": float("inf"), "end": float("-inf")},
        {"start": 10**400, "end": 10**400},
    ],
)
def test_search_marks_missing_or_invalid_timestamps_as_unavailable(
    timestamps: dict[str, object],
) -> None:
    result = search_transcript([{"text": "讨论 Aurora。", **timestamps}], "Aurora")

    assert result["count"] == 1
    hit = result["results"][0]
    assert hit["start"] is None
    assert hit["end"] is None
    assert hit["timestamp_available"] is False
    assert hit["timestamp_message"] == "该命中片段没有可用的开始时间戳，无法跳转播放。"
    assert hit["context"] == "讨论 ⟦Aurora⟧。"


@pytest.mark.parametrize(
    ("timestamps", "expected_end"),
    [
        ({"start": 0, "end": 0}, 0),
        ({"start": 0.0, "end": 2.5}, 2.5),
        ({"start": 0}, None),
        ({"start": 0, "end": False}, None),
        ({"start": 2, "end": 1}, None),
    ],
)
def test_search_keeps_valid_start_seekable_without_a_valid_end(
    timestamps: dict[str, object], expected_end: float | None
) -> None:
    result = search_transcript([{"text": "Aurora", **timestamps}], "Aurora")

    hit = result["results"][0]
    assert hit["start"] == timestamps["start"]
    assert hit["end"] == expected_end
    assert hit["timestamp_available"] is True
    assert hit["timestamp_message"] == ""


def test_cross_meeting_search_preserves_location_without_a_start_timestamp() -> None:
    meeting = {
        "id": "m1",
        "meeting_name": "历史会议",
        "meeting_date": "2026-04-10",
        "segments": [{"end": 5, "speaker": "林然", "text": "讨论 Aurora。"}],
    }

    result = search_meetings([meeting], "Aurora")

    assert result["count"] == 1
    hit = result["results"][0]
    assert (hit["meeting_id"], hit["meeting_name"], hit["meeting_date"]) == (
        "m1",
        "历史会议",
        "2026-04-10",
    )
    assert hit["segment_index"] == 0
    assert hit["context"] == "讨论 ⟦Aurora⟧。"
    assert hit["start"] is None
    assert hit["end"] == 5
    assert hit["timestamp_available"] is False
    assert hit["timestamp_message"] == "该命中片段没有可用的开始时间戳，无法跳转播放。"


def test_cross_meeting_empty_query_stays_compatible_and_no_match_has_chinese_message() -> None:
    meetings = [{"id": "m1", "segments": [{"text": "Aurora"}]}]

    assert search_meetings(meetings, "") == {"query": "", "count": 0, "results": []}
    assert search_meetings(meetings, "不存在") == {
        "query": "不存在",
        "count": 0,
        "results": [],
        "message": "没有找到匹配内容。",
    }
    assert search_meetings(meetings, "Aurora", meeting_id="other")["message"] == (
        "没有找到匹配内容。"
    )


def test_cross_meeting_search_filters_by_inclusive_date_and_meeting() -> None:
    meetings = [
        {
            "id": "a1",
            "meeting_name": "产品评审",
            "meeting_date": "2026-04-10",
            "segments": [
                {"start": 12.0, "end": 14.0, "speaker": "林然（产品）", "text": "下周发布 Aurora。"}
            ],
        },
        {
            "id": "b2",
            "meeting_name": "发布复盘",
            "meeting_date": "2026-04-11",
            "segments": [
                {"start": 3.0, "end": 5.0, "speaker": "周宁", "text": "Aurora 已完成发布。"}
            ],
        },
        {
            "id": "c3",
            "meeting_name": "旧会议",
            "meeting_date": "2026-04-09",
            "segments": [{"start": 1.0, "end": 2.0, "text": "讨论 Aurora。"}],
        },
    ]

    result = search_meetings(
        meetings, "Aurora", date_from="2026-04-10", date_to="2026-04-11"
    )

    assert result["count"] == 2
    first, second = result["results"]
    assert (first["meeting_id"], first["meeting_name"], first["meeting_date"]) == (
        "a1",
        "产品评审",
        "2026-04-10",
    )
    assert (first["segment_index"], first["start"], first["end"], first["speaker"]) == (
        0,
        12.0,
        14.0,
        "林然（产品）",
    )
    assert first["context"] == "下周发布 ⟦Aurora⟧。"
    assert second["meeting_id"] == "b2"
    assert first["id"] != second["id"]

    selected = search_meetings(meetings, "Aurora", meeting_id="b2")
    assert selected["count"] == 1
    assert selected["results"][0]["meeting_id"] == "b2"


def test_cross_meeting_search_filters_by_speaker() -> None:
    meetings = [
        {
            "id": "a1",
            "segments": [
                {"speaker": "林然", "text": "讨论 Aurora。"},
                {"speaker": "周宁", "text": "确认 Aurora。"},
            ],
        },
        {"id": "b2", "segments": [{"speaker": "周宁", "text": "发布 Aurora。"}]},
    ]

    result = search_meetings(meetings, "Aurora", speaker="周宁")

    assert result["count"] == 2
    assert [hit["meeting_id"] for hit in result["results"]] == ["a1", "b2"]
    assert all(hit["speaker"] == "周宁" for hit in result["results"])


def test_cross_meeting_search_uses_latest_segments_and_validates_date_range() -> None:
    meeting = {
        "id": "m1",
        "meeting_name": "校对后的会议",
        "meeting_date": "2026-04-10",
        "segments": [{"start": 8.0, "end": 9.0, "speaker": "林然", "text": "改正后的名称。"}],
    }

    result = search_meetings([meeting], "改正后的名称")

    assert result["count"] == 1
    assert result["results"][0]["match"] == "改正后的名称"
    assert result["results"][0]["speaker"] == "林然"

    try:
        search_meetings([meeting], "名称", date_from="2026-04-11", date_to="2026-04-10")
    except ValueError as error:
        assert str(error) == "开始日期不能晚于结束日期"
    else:
        raise AssertionError("日期范围倒置时应返回可读错误")
