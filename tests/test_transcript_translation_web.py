"""双语字幕 HTTP 导出冒烟验证。"""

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


def test_bilingual_srt_export_keeps_timeline_and_edited_translation(tmp_path: Path) -> None:
    segments = [
        {
            "id": "seg-1",
            "start": 1.25,
            "end": 3.5,
            "speaker": "林青",
            "text": "我们周五发布第一版。",
            "translation": "We will ship the first draft on Friday.",
        },
        {
            "id": "seg-2",
            "start": 3.75,
            "end": 5.0,
            "text": "下一段尚未翻译。",
            "translation": "",
        },
    ]

    with _serve_record(tmp_path / "transcript.json") as base_url:
        request = Request(
            f"{base_url}/api/export/bilingual",
            data=json.dumps({"segments": segments, "format": "srt"}, ensure_ascii=False).encode(
                "utf-8"
            ),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            subtitle = response.read().decode("utf-8")
            assert response.headers["Content-Disposition"].endswith(
                'filename="transcript-bilingual.srt"'
            )

    assert subtitle == (
        "1\n"
        "00:00:01,250 --> 00:00:03,500\n"
        "林青：我们周五发布第一版。\n"
        "We will ship the first draft on Friday.\n"
    )
