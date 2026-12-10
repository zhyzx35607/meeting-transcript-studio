"""发言人颜色保存与恢复的 HTTP 功能冒烟验证。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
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


def _json_request(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request) as response:
        return json.loads(response.read())


def test_speaker_colors_save_normalize_and_restore(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0.0, "end": 1.0, "text": "开场", "speaker": "甲方"},
        {"start": 1.0, "end": 2.0, "text": "回应", "speaker": "乙方"},
    ]

    with _serve_record(transcript_path) as base_url:
        saved = _json_request(
            f"{base_url}/api/transcript/save",
            {
                "segments": segments,
                "speakers": ["甲方", "乙方"],
                "speaker_colors": {
                    "甲方": "#1a73e8",
                    "乙方": "#d93025",
                    "已删除发言人": "#ffffff",
                },
            },
        )
        assert saved["speaker_colors"] == {"甲方": "#1A73E8", "乙方": "#D93025"}

        with pytest.raises(HTTPError) as error:
            _json_request(
                f"{base_url}/api/transcript/save",
                {
                    "segments": segments,
                    "speakers": ["甲方", "乙方"],
                    "speaker_colors": {"甲方": "blue"},
                },
            )
        assert error.value.code == 400

    with _serve_record(transcript_path) as base_url:
        restored = _json_request(f"{base_url}/api/transcript")
        assert restored["speaker_colors"] == {"甲方": "#1A73E8", "乙方": "#D93025"}
        assert restored["segments"] == segments

        remaining_segments = [segments[0]]
        saved_after_removal = _json_request(
            f"{base_url}/api/transcript/save",
            {"segments": remaining_segments, "speakers": ["甲方"]},
        )
        assert saved_after_removal["speaker_colors"] == {"甲方": "#1A73E8"}

    with _serve_record(transcript_path) as base_url:
        restored_after_removal = _json_request(f"{base_url}/api/transcript")
        assert restored_after_removal["speakers"] == ["甲方"]
        assert restored_after_removal["speaker_colors"] == {"甲方": "#1A73E8"}
