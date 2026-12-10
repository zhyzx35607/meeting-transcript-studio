"""发言时长、轮次和占比统计。"""

from meeting_transcript_studio.speaker_stats import summarize_speaker_stats


def test_speaker_stats_include_unlabelled_turns_and_shares() -> None:
    rows = summarize_speaker_stats(
        [
            {"start": 0, "end": 2, "speaker": "甲"},
            {"start": 2, "end": 5, "speaker": "乙"},
            {"start": 5, "end": 6, "speaker": "甲"},
            {"start": 6, "end": 7, "speaker": None},
        ],
        ["甲", "乙", "丙"],
    )

    assert rows == [
        {
            "speaker": "甲",
            "count": 2,
            "duration_seconds": 3.0,
            "duration_share": 3 / 7,
            "count_share": 0.5,
        },
        {
            "speaker": "乙",
            "count": 1,
            "duration_seconds": 3.0,
            "duration_share": 3 / 7,
            "count_share": 0.25,
        },
        {
            "speaker": "丙",
            "count": 0,
            "duration_seconds": 0.0,
            "duration_share": 0.0,
            "count_share": 0.0,
        },
        {
            "speaker": None,
            "count": 1,
            "duration_seconds": 1.0,
            "duration_share": 1 / 7,
            "count_share": 0.25,
        },
    ]


def test_speaker_stats_return_zero_shares_for_empty_meeting() -> None:
    assert summarize_speaker_stats([], ["甲"]) == [
        {
            "speaker": "甲",
            "count": 0,
            "duration_seconds": 0.0,
            "duration_share": 0.0,
            "count_share": 0.0,
        }
    ]
