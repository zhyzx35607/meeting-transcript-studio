"""会议章节标记 API 的真实持久化冒烟测试。"""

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


def _request(
    url: str, method: str = "GET", payload: dict[str, object] | None = None
) -> tuple[dict[str, object] | None, str | None]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urlopen(request) as response:
        body = response.read().decode("utf-8")
        if response.headers.get_content_type() == "text/markdown":
            return None, body
        return json.loads(body), None


def test_chapter_marker_crud_persists_and_exports_timestamps(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps({"segments": [], "chapter_markers": None, "audio_duration": 10_000}),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        listing, _ = _request(f"{base_url}/api/chapter-markers")
        assert listing["markers"] == []
        first, _ = _request(
            f"{base_url}/api/chapter-markers", "POST", {"title": "预算讨论", "time": 125}
        )
        second, _ = _request(
            f"{base_url}/api/chapter-markers", "POST", {"title": "发布计划", "time": 3725}
        )
        first_marker = first["marker"]
        second_marker = second["marker"]
        marker_id = first_marker["id"]

        renamed, _ = _request(
            f"{base_url}/api/chapter-markers/{marker_id}",
            "PATCH",
            {"title": "预算复盘"},
        )
        assert renamed["marker"] == {"id": marker_id, "title": "预算复盘", "time": 125.0}
        moved, _ = _request(f"{base_url}/api/chapter-markers/{marker_id}", "PATCH", {"time": 130})
        assert moved["marker"] == {"id": marker_id, "title": "预算复盘", "time": 130.0}
        _request(
            f"{base_url}/api/transcript/save",
            "POST",
            {"segments": [], "speakers": [], "speaker_colors": {}},
        )

    saved = json.loads(transcript_path.read_text(encoding="utf-8"))
    assert [(item["title"], item["time"]) for item in saved["chapter_markers"]] == [
        ("预算复盘", 130.0),
        ("发布计划", 3725.0),
    ]

    with _serve_record(transcript_path) as base_url:
        listing, _ = _request(f"{base_url}/api/chapter-markers")
        assert listing["markers"] == saved["chapter_markers"]
        _, markdown = _request(f"{base_url}/api/chapter-markers.md")
        assert markdown == "# 会议章节目录\n\n- 00:02:10 预算复盘\n- 01:02:05 发布计划\n"
        deleted, _ = _request(f"{base_url}/api/chapter-markers/{second_marker['id']}", "DELETE")
        assert [item["title"] for item in deleted["markers"]] == ["预算复盘"]
