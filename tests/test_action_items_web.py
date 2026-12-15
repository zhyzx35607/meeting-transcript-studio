"""会议行动项创建、编辑、持久化与导出 HTTP 冒烟测试。"""

from __future__ import annotations

import csv
import io
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from meeting_transcript_studio.web import TranscriptRequestHandler


@contextmanager
def _serve_record(path: Path) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), TranscriptRequestHandler)
    server.transcript_path = path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _request(
    url: str,
    payload: dict[str, object] | None = None,
    *,
    method: str | None = None,
) -> tuple[dict[str, object] | None, bytes, dict[str, str]]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method=method or ("POST" if payload is not None else "GET"),
    )
    with urlopen(request) as response:
        raw = response.read()
        content_type = response.headers.get("Content-Type", "")
        headers = dict(response.headers.items())
    if "json" in content_type:
        return json.loads(raw), raw, headers
    return None, raw, headers


def test_action_items_survive_restart_and_export_markdown_and_csv(tmp_path: Path) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    segments = [
        {"start": 4.2, "end": 8.6, "text": "乙方将在周五前提交预算方案。", "speaker": "乙方"},
        {"start": 8.7, "end": 11.3, "text": "甲方负责复核预算方案。", "speaker": "甲方"},
    ]

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": segments})
        created, _, _ = _request(
            f"{base_url}/api/action-items",
            {
                "segment_index": 0,
                "text": "整理并分享预算方案。",
                "source_text": "乙方将在周五前提交预算方案。",
                "assignee": "乙方",
                "due_date": "",
            },
        )
        second, _, _ = _request(
            f"{base_url}/api/action-items",
            {
                "segment_index": 1,
                "text": "甲方负责复核预算方案。",
                "assignee": "",
                "due_date": "",
            },
        )
        assert created is not None and second is not None
        item = created["item"]
        assert isinstance(item, dict)
        assert item["text"] == "整理并分享预算方案。"
        assert item["source_text"] == segments[0]["text"]
        item_id = item["id"]

        edited, _, _ = _request(
            f"{base_url}/api/action-items/{item_id}",
            {"assignee": "王敏", "due_date": "2026-12-11", "status": "done"},
            method="PATCH",
        )
        assert edited is not None
        assert edited["item"]["assignee"] == "王敏"
        assert edited["item"]["due_date"] == "2026-12-11"
        assert edited["item"]["status"] == "done"
        assert edited["item"]["source_text"] == segments[0]["text"]
        assert edited["item"]["speaker"] == "乙方"
        assert edited["item"]["start"] == 4.2

        open_items, _, _ = _request(f"{base_url}/api/action-items?status=open")
        done_items, _, _ = _request(f"{base_url}/api/action-items?status=done")
        assert [row["text"] for row in open_items["items"]] == [segments[1]["text"]]
        assert [row["id"] for row in done_items["items"]] == [item_id]
        filtered_items, _, _ = _request(
            f"{base_url}/api/action-items?{urlencode({'status': 'done', 'assignee': '王敏', 'due_date': '2026-12-11'})}"
        )
        unassigned_items, _, _ = _request(
            f"{base_url}/api/action-items?{urlencode({'status': 'open', 'assignee': ''})}"
        )
        assert [row["id"] for row in filtered_items["items"]] == [item_id]
        assert [row["text"] for row in unassigned_items["items"]] == [segments[1]["text"]]

    # A fresh server instance proves the action item was written to disk.
    with _serve_record(transcript_path) as base_url:
        restored, _, _ = _request(f"{base_url}/api/action-items?status=all")
        assert len(restored["items"]) == 2
        persisted = next(row for row in restored["items"] if row["id"] == item_id)
        assert persisted["assignee"] == "王敏"
        assert persisted["status"] == "done"
        assert persisted["segment_index"] == 0
        assert persisted["text"] == "整理并分享预算方案。"
        assert persisted["source_text"] == segments[0]["text"]

        _request(
            f"{base_url}/api/minutes/save",
            {
                "meeting_name": "产品规划评审会",
                "meeting_date": "2026-12-10",
                "summary": "确认预算方案和复核安排。",
            },
        )

        _, markdown_bytes, markdown_headers = _request(
            f"{base_url}/api/action-items/export?format=markdown"
        )
        markdown = markdown_bytes.decode("utf-8")
        assert "王敏" in markdown
        assert "2026-12-11" in markdown
        assert "整理并分享预算方案。" in markdown
        assert "乙方将在周五前提交预算方案。" in markdown
        assert markdown_headers["Content-Type"]
        assert 'filename="meeting-action-items.md"' in markdown_headers["Content-Disposition"]
        assert "filename*=UTF-8''" in markdown_headers["Content-Disposition"]

        _, csv_bytes, csv_headers = _request(f"{base_url}/api/action-items/export?format=csv")
        rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
        assert len(rows) == 2
        assert any(row["负责人"] == "王敏" and row["状态"] == "已完成" for row in rows)
        assert any(
            row["行动项"] == "整理并分享预算方案。"
            and row["原文片段"] == "乙方将在周五前提交预算方案。"
            for row in rows
        )
        assert any(row["原文片段"] == segments[1]["text"] for row in rows)
        assert "csv" in csv_headers["Content-Type"]

        _, ics_bytes, ics_headers = _request(
            f"{base_url}/api/action-items/export?format=ics"
        )
        ics = ics_bytes.decode("utf-8")
        unfolded_ics = ics.replace("\r\n ", "")
        assert ics.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
        assert "DTSTART;VALUE=DATE:20261211" in unfolded_ics
        assert "SUMMARY:整理并分享预算方案。" in unfolded_ics
        assert "来源会议：产品规划评审会" in unfolded_ics
        assert "转写原文：乙方将在周五前提交预算方案。" in unfolded_ics
        assert segments[1]["text"] not in unfolded_ics
        assert "text/calendar" in ics_headers["Content-Type"]
        assert 'filename="meeting-action-items.ics"' in ics_headers["Content-Disposition"]
        assert "filename*=UTF-8''" in ics_headers["Content-Disposition"]
        assert ics_headers["X-MTS-ICS-Exported-Count"] == "1"
        assert ics_headers["X-MTS-ICS-Skipped-Count"] == "1"

        filtered_markdown, filtered_bytes, _ = _request(
            f"{base_url}/api/action-items/export?{urlencode({'format': 'markdown', 'status': 'done', 'assignee': '王敏', 'due_date': '2026-12-11'})}"
        )
        assert filtered_markdown is None
        assert "整理并分享预算方案。" in filtered_bytes.decode("utf-8")
        assert segments[1]["text"] not in filtered_bytes.decode("utf-8")

        _request(f"{base_url}/api/action-items/{second['item']['id']}", method="DELETE")
        remaining, _, _ = _request(f"{base_url}/api/action-items?status=open")
        assert remaining["items"] == []


def test_suggest_action_items_uses_saved_transcript_and_keeps_candidates_editable(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    segments = [
        {
            "start": 14.5,
            "end": 18.0,
            "text": "王敏负责在2026年12月20日前提交预算方案。",
            "speaker": "主持人",
        },
        {"start": 19.0, "end": 21.0, "text": "这个预算为什么超了？", "speaker": "主持人"},
    ]

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": segments})
        suggested, _, _ = _request(f"{base_url}/api/action-items/suggest", {})
        assert suggested is not None
        assert suggested["candidates"] == [
            {
                "segment_index": 0,
                "text": segments[0]["text"],
                "source_text": segments[0]["text"],
                "char_start": 0,
                "char_end": len(segments[0]["text"]),
                "assignee": "王敏",
                "due_date": "2026-12-20",
            }
        ]

        saved, _, _ = _request(f"{base_url}/api/action-items?status=all")
        assert saved["items"] == []


def test_create_action_item_keeps_selected_repeated_quote_anchor(tmp_path: Path) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    text = "先复核预算，再提交预算。"
    anchor = text.rindex("预算")

    with _serve_record(transcript_path) as base_url:
        _request(
            f"{base_url}/api/transcript/save",
            {"segments": [{"start": 4.0, "end": 7.0, "text": text, "speaker": "王敏"}]},
        )
        created, _, _ = _request(
            f"{base_url}/api/action-items",
            {
                "segment_index": 0,
                "text": "提交预算",
                "source_text": "预算",
                "char_start": anchor,
                "char_end": anchor + len("预算"),
            },
        )

    item = created["item"]
    assert item["source_text"] == "预算"
    assert item["char_start"] == anchor
    assert item["char_end"] == anchor + len("预算")


def test_invalid_action_item_filter_returns_400_without_changing_saved_data(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    segments = [
        {"start": 2.0, "end": 4.0, "text": "提交预算方案。", "speaker": "甲"},
    ]

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": segments})
        _request(
            f"{base_url}/api/action-items",
            {"segment_index": 0, "text": "提交预算方案。", "source_text": "提交预算方案。"},
        )
        action_items_path = transcript_path.with_name("action_items.json")
        saved_before = action_items_path.read_bytes()

        with pytest.raises(HTTPError) as raised:
            urlopen(f"{base_url}/api/action-items?status=archived")
        assert raised.value.code == 400
        assert json.loads(raised.value.read())["error"]
        assert action_items_path.read_bytes() == saved_before


def test_action_item_anchors_follow_split_and_survive_restart(tmp_path: Path) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    original = [
        {"start": 4.0, "end": 8.0, "text": "先完成预算方案并通知项目组。", "speaker": "发言人甲"},
        {"start": 10.0, "end": 12.0, "text": "会后整理会议纪要。", "speaker": "发言人乙"},
    ]
    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": original})
        left_item, _, _ = _request(
            f"{base_url}/api/action-items",
            {"segment_index": 0, "text": "完成并通知", "source_text": "预算方案"},
        )
        shifted_item, _, _ = _request(
            f"{base_url}/api/action-items",
            {"segment_index": 1, "text": "整理会议纪要", "source_text": "整理会议纪要"},
        )
        split = [
            {"start": 4.0, "end": 6.0, "text": "先完成预算方案", "speaker": "发言人甲"},
            {"start": 6.0, "end": 8.0, "text": "并通知项目组。", "speaker": "发言人甲"},
            original[1],
        ]
        _request(f"{base_url}/api/transcript/save", {"segments": split})
        _, _, _ = _request(
            f"{base_url}/api/action-items/reanchor",
            {
                "anchors": [
                    {"id": left_item["item"]["id"], "segment_index": 0, "char_start": 3, "char_end": 7},
                    {"id": shifted_item["item"]["id"], "segment_index": 2, "char_start": 2, "char_end": 8},
                ]
            },
        )

    with _serve_record(transcript_path) as base_url:
        restored, _, _ = _request(f"{base_url}/api/action-items?status=all")
        by_id = {item["id"]: item for item in restored["items"]}
        left = by_id[left_item["item"]["id"]]
        shifted = by_id[shifted_item["item"]["id"]]
        assert (left["segment_index"], left["source_text"], left["start"], left["end"]) == (
            0, "预算方案", 4.0, 6.0
        )
        assert (shifted["segment_index"], shifted["source_text"], shifted["start"]) == (
            2, "整理会议纪要", 10.0
        )
