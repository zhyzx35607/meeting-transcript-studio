"""完整转录 Markdown 下载的真实 HTTP 集成测试。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.client import HTTPMessage
from http.server import ThreadingHTTPServer
from pathlib import Path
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
    url: str, payload: dict[str, object], *, method: str = "POST"
) -> tuple[str, HTTPMessage]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8"), response.headers


@pytest.fixture
def saved_meeting_with_action_items(tmp_path: Path) -> Path:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "meeting_date": "2026-12-19",
                "segments": [
                    {
                        "start": 1,
                        "end": 4,
                        "text": "预算方案需要在周五前重新复核。",
                        "speaker": "林然",
                    },
                    {
                        "start": 9,
                        "end": 12,
                        "text": "下周发布安排已经确认。",
                        "speaker": "周宁",
                    },
                    {
                        "start": 14,
                        "end": 16,
                        "text": "风险清单等待补充。",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    with _serve_record(transcript_path) as base_url:
        created, _ = _request(
            f"{base_url}/api/action-items",
            {
                "segment_index": 0,
                "text": "复核并发送最终预算。",
                "source_text": "预算方案需要在周五前重新复核。",
                "assignee": "王敏",
                "due_date": "2026-12-20",
            },
        )
        item_id = json.loads(created)["item"]["id"]
        _request(
            f"{base_url}/api/action-items/{item_id}",
            {"status": "done"},
            method="PATCH",
        )
        _request(
            f"{base_url}/api/action-items",
            {
                "segment_index": 1,
                "text": "确认发布值班表。",
                "source_text": "下周发布安排已经确认。",
            },
        )
    return transcript_path


def test_markdown_download_preserves_transcript_content_and_download_headers(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 9,
                        "end": 12.5,
                        "text": "先记录的第二段原话。",
                        "speaker": "周宁",
                    },
                    {
                        "start": 1,
                        "end": 4.25,
                        "text": "后记录的第一段原话。",
                        "speaker": "林然",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        request = Request(
            f"{base_url}/api/export",
            data=json.dumps({"format": "markdown"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            content = response.read().decode("utf-8")
            headers = response.headers

    assert content == (
        "# 产品评审\n\n"
        "**00:00:09:000–00:00:12:500** 周宁：先记录的第二段原话。\n\n"
        "**00:00:01:000–00:00:04:250** 林然：后记录的第一段原话。\n"
    )
    assert headers["Content-Type"] == "text/markdown; charset=utf-8"
    assert headers["Content-Disposition"] == 'attachment; filename="transcript.md"'


@pytest.mark.parametrize("format_name", ["markdown", "md"])
def test_full_markdown_download_includes_saved_action_items(
    saved_meeting_with_action_items: Path, format_name: str
) -> None:
    with _serve_record(saved_meeting_with_action_items) as base_url:
        content, headers = _request(f"{base_url}/api/export", {"format": format_name})

    assert content == (
        "# 产品评审\n\n"
        "**00:00:01:000–00:00:04:000** 林然：预算方案需要在周五前重新复核。\n\n"
        "**00:00:09:000–00:00:12:000** 周宁：下周发布安排已经确认。\n\n"
        "**00:00:14:000–00:00:16:000** 未标注：风险清单等待补充。\n\n"
        "## 会议行动项\n\n"
        "- [x] 复核并发送最终预算。\n"
        "  - 负责人：王敏；截止日期：2026-12-20；原文：林然 00:00:01–00:00:04\n"
        "  - 转写片段 1：预算方案需要在周五前重新复核。\n"
        "- [ ] 确认发布值班表。\n"
        "  - 负责人：未指定；截止日期：未指定；原文：周宁 00:00:09–00:00:12\n"
        "  - 转写片段 2：下周发布安排已经确认。\n"
    )
    assert headers["Content-Type"] == "text/markdown; charset=utf-8"
    assert headers["Content-Disposition"] == 'attachment; filename="transcript.md"'


@pytest.mark.parametrize(
    ("payload", "expected_text", "excluded_text"),
    [
        (
            {"format": "markdown", "query": "预算"},
            "预算方案需要在周五前重新复核。",
            "下周发布安排已经确认。",
        ),
        (
            {"format": "md", "query": "预算"},
            "预算方案需要在周五前重新复核。",
            "下周发布安排已经确认。",
        ),
        (
            {"format": "markdown", "speaker": "林然"},
            "预算方案需要在周五前重新复核。",
            "下周发布安排已经确认。",
        ),
        (
            {"format": "md", "speaker": "林然"},
            "预算方案需要在周五前重新复核。",
            "下周发布安排已经确认。",
        ),
        (
            {"format": "markdown", "unlabeled": True},
            "风险清单等待补充。",
            "预算方案需要在周五前重新复核。",
        ),
        (
            {"format": "md", "query": "预算", "speaker": "林然"},
            "预算方案需要在周五前重新复核。",
            "下周发布安排已经确认。",
        ),
    ],
)
def test_filtered_markdown_download_excludes_meeting_action_items(
    saved_meeting_with_action_items: Path,
    payload: dict[str, object],
    expected_text: str,
    excluded_text: str,
) -> None:
    with _serve_record(saved_meeting_with_action_items) as base_url:
        content, _ = _request(f"{base_url}/api/export", payload)

    assert expected_text in content
    assert excluded_text not in content
    assert "会议行动项" not in content
    assert "复核并发送最终预算。" not in content
    assert "确认发布值班表。" not in content
    assert "王敏" not in content
    assert "2026-12-20" not in content


@pytest.mark.parametrize("format_name", ["txt", "srt", "vtt", "json", "html"])
def test_other_transcript_formats_exclude_meeting_action_items(
    saved_meeting_with_action_items: Path, format_name: str
) -> None:
    with _serve_record(saved_meeting_with_action_items) as base_url:
        content, _ = _request(f"{base_url}/api/export", {"format": format_name})

    assert "预算方案需要在周五前重新复核。" in content
    assert "下周发布安排已经确认。" in content
    assert "风险清单等待补充。" in content
    assert "会议行动项" not in content
    assert "复核并发送最终预算。" not in content
    assert "确认发布值班表。" not in content
    assert "王敏" not in content
    assert "2026-12-20" not in content
