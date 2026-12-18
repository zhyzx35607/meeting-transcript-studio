"""议题章节生成的关键行为。"""

from __future__ import annotations

import pytest

from meeting_transcript_studio.topic_chapters import generate_chapters


def test_generation_splits_distinct_topics_and_uses_playable_ranges() -> None:
    segments = [
        {"start": 0, "end": 30, "text": "项目发布：四月推出 Orion 产品，市场团队准备宣传材料。"},
        {"start": 40, "end": 70, "text": "发布计划还要确定客户通知和上线流程。"},
        {"start": 80, "end": 110, "text": "项目发布结束，接下来确认时间安排。"},
        {"start": 120, "end": 140, "text": "预算审查：财务团队确认云服务成本和季度支出上限。"},
        {"start": 150, "end": 170, "text": "基础设施预算需要覆盖存储和服务器费用。"},
        {"start": 180, "end": 200, "text": "预算方案将在季度会议后批准。"},
    ]

    chapters = generate_chapters(segments)

    assert len(chapters) == 2
    assert chapters[0]["start"] == 0
    assert chapters[0]["end"] == 110
    assert "发布" in chapters[0]["title"]
    assert chapters[1]["start"] == 120
    assert chapters[1]["end"] == 200
    assert "预算审查" in chapters[1]["title"]


def test_generation_omits_zero_duration_segments_and_rejects_bad_order() -> None:
    assert generate_chapters([
        {"start": 0, "end": 0, "text": "无法播放的空时长片段。"},
        {"start": 1, "end": 2, "text": "有效讨论内容。"},
    ]) == [{"title": "有效讨论内容", "start": 1.0, "end": 2.0}]

    with pytest.raises(ValueError, match="按开始时间排序"):
        generate_chapters([
            {"start": 5, "end": 6, "text": "后面的片段。"},
            {"start": 1, "end": 2, "text": "前面的片段。"},
        ])


def test_generation_does_not_split_overlapping_transcript_segments() -> None:
    segments = [
        {"start": 0, "end": 110, "text": "alpha launch quartz orbit"},
        {"start": 5, "end": 20, "text": "alpha launch quartz satellite"},
        {"start": 15, "end": 30, "text": "alpha launch orbit telescope"},
        {"start": 25, "end": 40, "text": "alpha launch quartz comet"},
        {"start": 35, "end": 50, "text": "alpha launch orbit asteroid"},
        {"start": 45, "end": 100, "text": "alpha launch quartz nebula"},
        {"start": 55, "end": 65, "text": "budget finance ledger invoice"},
        {"start": 120, "end": 130, "text": "budget finance ledger payroll"},
        {"start": 135, "end": 145, "text": "budget finance ledger audit"},
    ]

    chapters = generate_chapters(segments)

    assert [(chapter["start"], chapter["end"]) for chapter in chapters] == [(0.0, 145.0)]
