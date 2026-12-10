"""会议待办创建、编辑、持久化与导出 HTTP 冒烟测试。"""

from __future__ import annotations

import csv
import io
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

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
        headers = {"Content-Type": content_type}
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

        _, markdown_bytes, markdown_headers = _request(
            f"{base_url}/api/action-items/export?format=markdown"
        )
        markdown = markdown_bytes.decode("utf-8")
        assert "王敏" in markdown
        assert "2026-12-11" in markdown
        assert "整理并分享预算方案。" in markdown
        assert "乙方将在周五前提交预算方案。" in markdown
        assert markdown_headers["Content-Type"]

        _, csv_bytes, csv_headers = _request(f"{base_url}/api/action-items/export?format=csv")
        rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
        assert len(rows) == 2
        assert any(row["负责人"] == "王敏" and row["状态"] == "已完成" for row in rows)
        assert any(
            row["待办"] == "整理并分享预算方案。"
            and row["原文片段"] == "乙方将在周五前提交预算方案。"
            for row in rows
        )
        assert any(row["原文片段"] == segments[1]["text"] for row in rows)
        assert "csv" in csv_headers["Content-Type"]
