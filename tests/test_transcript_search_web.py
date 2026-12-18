"""Transcript search speaker filters over the HTTP API."""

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


def _search(url: str, payload: dict[str, object]) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def test_search_api_filters_by_speaker_and_unlabeled_segments(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 0, "end": 2, "speaker": "周宁", "text": "讨论 Aurora。"},
                    {"start": 2, "end": 4, "speaker": " 林然 ", "text": "讨论 Aurora。"},
                    {"start": 4, "end": 6, "speaker": None, "text": "讨论 Aurora。"},
                    {"start": 6, "end": 8, "speaker": "", "text": "讨论 Aurora。"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        by_speaker = _search(
            f"{base_url}/api/search", {"query": "Aurora", "speaker": "林然"}
        )
        unlabeled = _search(
            f"{base_url}/api/search", {"query": "Aurora", "unlabeled": True}
        )
        no_match = _search(
            f"{base_url}/api/search", {"query": "Aurora", "speaker": "未参会"}
        )

    assert by_speaker["count"] == 1
    assert by_speaker["results"][0]["segment_index"] == 1
    assert [hit["segment_index"] for hit in unlabeled["results"]] == [2, 3]
    assert no_match["count"] == 0
    assert no_match["message"] == "没有找到匹配内容。"


def test_search_api_matches_chinese_without_mutating_saved_transcript(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = json.dumps(
        {
            "segments": [
                {
                    "start": 12.5,
                    "end": 15.0,
                    "speaker": "林然",
                    "text": "周五发布第一版。会后复核发布时间。",
                }
            ]
        },
        ensure_ascii=False,
        indent=2,
    )
    transcript_path.write_text(original, encoding="utf-8")

    with _serve_record(transcript_path) as base_url:
        result = _search(f"{base_url}/api/search", {"query": "发布时间"})

    assert result["count"] == 1
    assert result["results"][0]["match"] == "发布时间"
    assert result["results"][0]["context"] == "周五发布第一版。会后复核⟦发布时间⟧。"
    assert transcript_path.read_text(encoding="utf-8") == original
