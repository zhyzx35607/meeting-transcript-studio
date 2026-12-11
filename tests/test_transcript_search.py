from meeting_transcript_studio.transcript_search import search_transcript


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
