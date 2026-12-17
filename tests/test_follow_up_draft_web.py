"""跟进草稿 API 的会议摘要、行动项与来源信息测试。"""

from __future__ import annotations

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


def _json_request(
    url: str, payload: dict[str, object] | None = None
) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def test_follow_up_draft_get_includes_minutes_action_owner_and_source_time(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    segment = {
        "start": 63.25,
        "end": 68.5,
        "text": "李伟负责整理并分享预算方案。",
        "speaker": "李伟",
    }
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品规划评审会",
                "meeting_date": "2026-12-10",
                "minutes_summary": "确认预算方案并安排复核。",
                "segments": [segment],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        _json_request(
            f"{base_url}/api/action-items",
            {
                "segment_index": 0,
                "text": "整理并分享预算方案。",
                "source_text": segment["text"],
                "assignee": "王敏",
                "due_date": "",
            },
        )

        response = _json_request(f"{base_url}/api/follow-up-draft")

    assert set(response) == {"draft"}
    draft = response["draft"]
    assert isinstance(draft, str)
    assert "主题：产品规划评审会 会后跟进" in draft
    assert "会议：产品规划评审会" in draft
    assert "日期：2026-12-10" in draft
    assert "会议结论：\n确认预算方案并安排复核。" in draft
    assert "- 整理并分享预算方案。（负责人：王敏；状态：未完成）" in draft
    assert "转录来源：时间戳：01:03.25（来自转录）；发言人：李伟。" in draft
