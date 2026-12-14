"""行动项 iCalendar 导出测试。"""

from __future__ import annotations

from meeting_transcript_studio.action_items.ical import export_ics


def _unfold(ics: str) -> list[str]:
    unfolded: list[str] = []
    for line in ics.split("\r\n"):
        if line.startswith(" ") and unfolded:
            unfolded[-1] += line[1:]
        elif line:
            unfolded.append(line)
    return unfolded


def test_export_includes_event_metadata_and_escapes_text() -> None:
    ics = export_ics(
        [
            {
                "id": "action-1",
                "text": "提交预算,方案; review\\confirm\n第二行",
                "assignee": "王敏",
                "due_date": "2026-12-20",
                "source_text": "王敏负责提交预算方案。",
            },
            {"text": "没有截止日期", "due_date": ""},
            {"text": "日期无效", "due_date": "2026-02-30"},
        ],
        "预算,规划;评审",
    )
    lines = _unfold(ics)

    assert ics.startswith("BEGIN:VCALENDAR\r\n")
    assert ics.endswith("END:VCALENDAR\r\n")
    assert lines.count("BEGIN:VEVENT") == 1
    assert "DTSTART;VALUE=DATE:20261220" in lines
    assert "DTEND;VALUE=DATE:20261221" in lines
    assert "SUMMARY:提交预算\\,方案\\; review\\\\confirm\\n第二行" in lines
    assert (
        "DESCRIPTION:负责人：王敏\\n截止日期：2026-12-20\\n"
        "来源会议：预算\\,规划\\;评审\\n转写原文：王敏负责提交预算方案。"
    ) in lines


def test_export_skips_invalid_dates_and_uses_utf8_safe_folding() -> None:
    long_text = "提交" + "预算方案" * 50
    ics = export_ics(
        [
            {"text": long_text, "assignee": "王敏" * 20, "due_date": "2026-01-01"},
            {"text": "短格式", "due_date": "2026-1-01"},
            {"text": "紧凑格式", "due_date": "20260101"},
            {"text": "闰日无效", "due_date": "2025-02-29"},
        ],
        "季度预算评审会",
    )
    physical_lines = ics.split("\r\n")[:-1]
    logical_lines = _unfold(ics)

    assert all(len(line.encode("utf-8")) <= 75 for line in physical_lines)
    assert any(line.startswith(" ") for line in physical_lines)
    assert len(physical_lines) > len(logical_lines)
    assert sum(line == "BEGIN:VEVENT" for line in logical_lines) == 1
    assert f"SUMMARY:{long_text}" in logical_lines
    assert any(line.startswith("DESCRIPTION:负责人：" + "王敏" * 20) for line in logical_lines)


def test_maximum_iso_date_still_exports_a_one_day_event() -> None:
    lines = _unfold(
        export_ics([{"text": "最后一天", "due_date": "9999-12-31"}], "会议")
    )

    assert "DTSTART;VALUE=DATE:99991231" in lines
    assert not any(line.startswith("DTEND;") for line in lines)
    assert "SUMMARY:最后一天" in lines


def test_event_uid_is_stable_when_export_filters_change_order() -> None:
    target = {"id": "action-1", "text": "提交预算", "due_date": "2026-12-20"}
    first_export = _unfold(export_ics([target], "预算评审会"))
    filtered_export = _unfold(
        export_ics(
            [
                {"id": "action-2", "text": "无日期事项", "due_date": ""},
                target,
            ],
            "预算评审会",
        )
    )

    first_uid = next(line for line in first_export if line.startswith("UID:"))
    filtered_uid = next(line for line in filtered_export if line.startswith("UID:"))
    assert first_uid == filtered_uid
