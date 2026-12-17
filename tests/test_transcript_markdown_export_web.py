"""完整转录 Markdown 下载的真实 HTTP 集成测试。"""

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
