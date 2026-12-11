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


def test_search_is_case_insensitive_and_preserves_original_match() -> None:
    result = search_transcript([{"text": "Die Straße ist breit."}], "STRASSE")

    assert result["count"] == 1
    assert result["results"][0]["match"] == "Straße"
    assert result["results"][0]["context"] == "Die ⟦Straße⟧ ist breit."


def test_empty_or_unmatched_query_has_no_results() -> None:
    segments = [{"text": "只保存已校对的会议原文。"}]

    assert search_transcript(segments, "") == {"query": "", "count": 0, "results": []}
    assert search_transcript(segments, "不存在")["results"] == []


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
