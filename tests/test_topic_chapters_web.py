"""议题章节 API 的持久化与验证。"""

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


def _json_request(
    url: str,
    payload: dict[str, object] | None = None,
) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request) as response:
        return json.loads(response.read())


def test_generated_chapters_persist_and_refresh_after_transcript_edit(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0.0, "end": 4.0, "text": "We will launch the Orion project in April."},
        {"start": 60.0, "end": 65.0, "text": "The budget is approved for the launch."},
    ]
    transcript_path.write_text(
        json.dumps({"segments": segments, "audio_duration": 90.0}), encoding="utf-8"
    )

    with _serve_record(transcript_path) as base_url:
        generated = _json_request(f"{base_url}/api/topic-chapters")["chapters"]
        assert [(chapter["start"], chapter["end"]) for chapter in generated] == [
            (0.0, 4.0),
            (60.0, 65.0),
        ]
        assert all(chapter["title"] for chapter in generated)

    persisted = json.loads(transcript_path.read_text(encoding="utf-8"))
    assert persisted["topic_chapters_generated"] is True
    assert persisted["topic_chapters"] == generated

    with _serve_record(transcript_path) as base_url:
        assert _json_request(f"{base_url}/api/topic-chapters")["chapters"] == generated
        edited = [{**segments[0], "text": "The Neptune project launches in June."}, segments[1]]
        saved = _json_request(
            f"{base_url}/api/transcript/save",
            {"segments": edited, "speakers": []},
        )
        assert saved["topic_chapters_invalidated"] is True
        assert json.loads(transcript_path.read_text(encoding="utf-8"))["topic_chapters"] is None
        refreshed = _json_request(f"{base_url}/api/topic-chapters")["chapters"]
        assert refreshed[0]["title"] != generated[0]["title"]
        assert refreshed[0]["start"] == generated[0]["start"]
        assert refreshed[0]["end"] == generated[0]["end"]


def test_manual_chapters_survive_transcript_edits_and_reject_overlap(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0.0, "end": 10.0, "text": "Opening discussion."},
        {"start": 60.0, "end": 70.0, "text": "Closing discussion."},
    ]
    transcript_path.write_text(
        json.dumps({"segments": segments, "audio_duration": 90.0}), encoding="utf-8"
    )
    chapters = [
        {"title": "Opening", "start": 0.0, "end": 20.0},
        {"title": "Closing", "start": 60.0, "end": 80.0},
    ]

    with _serve_record(transcript_path) as base_url:
        assert (
            _json_request(f"{base_url}/api/topic-chapters", {"chapters": chapters})["chapters"]
            == chapters
        )

    with _serve_record(transcript_path) as base_url:
        edited = [{**segments[0], "text": "Updated opening discussion."}, segments[1]]
        saved = _json_request(
            f"{base_url}/api/transcript/save",
            {"segments": edited, "speakers": []},
        )
        assert saved["topic_chapters_invalidated"] is False
        assert _json_request(f"{base_url}/api/topic-chapters")["chapters"] == chapters

        with pytest.raises(HTTPError) as error:
            _json_request(
                f"{base_url}/api/topic-chapters",
                {
                    "chapters": [
                        {"title": "One", "start": 0.0, "end": 50.0},
                        {"title": "Two", "start": 40.0, "end": 80.0},
                    ]
                },
            )
        assert error.value.code == 400


def test_manual_chapter_edits_add_rename_adjust_and_delete_persist(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0.0, "end": 10.0, "text": "Opening discussion."},
        {"start": 30.0, "end": 40.0, "text": "Planning discussion."},
        {"start": 60.0, "end": 70.0, "text": "Closing discussion."},
    ]
    transcript_path.write_text(
        json.dumps({"segments": segments, "audio_duration": 90.0}), encoding="utf-8"
    )
    initial = [
        {"title": "Opening", "start": 0.0, "end": 20.0},
        {"title": "Closing", "start": 60.0, "end": 80.0},
    ]
    edited = [
        {"title": "Introduction", "start": 0.0, "end": 25.0},
        {"title": "Planning", "start": 30.0, "end": 55.0},
        {"title": "Closing", "start": 60.0, "end": 80.0},
    ]
    final = [edited[0], edited[2]]

    with _serve_record(transcript_path) as base_url:
        assert _json_request(
            f"{base_url}/api/topic-chapters", {"chapters": initial}
        )["chapters"] == initial
        assert _json_request(
            f"{base_url}/api/topic-chapters", {"chapters": edited}
        )["chapters"] == edited
        assert _json_request(
            f"{base_url}/api/topic-chapters", {"chapters": final}
        )["chapters"] == final

    with _serve_record(transcript_path) as base_url:
        assert _json_request(f"{base_url}/api/topic-chapters")["chapters"] == final

    persisted = json.loads(transcript_path.read_text(encoding="utf-8"))
    assert persisted["topic_chapters"] == final
    assert persisted["topic_chapters_generated"] is False


def test_replacement_and_undo_refresh_generated_chapters(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0.0, "end": 4.0, "text": "We will launch the Orion project in April."},
        {"start": 60.0, "end": 65.0, "text": "The budget is approved for the launch."},
    ]
    transcript_path.write_text(
        json.dumps({"segments": segments, "audio_duration": 90.0}), encoding="utf-8"
    )

    with _serve_record(transcript_path) as base_url:
        original = _json_request(f"{base_url}/api/topic-chapters")["chapters"]
        preview = _json_request(
            f"{base_url}/api/replace/preview", {"find": "Orion", "replacement": "Neptune"}
        )
        applied = _json_request(
            f"{base_url}/api/replace/apply",
            {
                "find": "Orion",
                "replacement": "Neptune",
                "selected": [preview["matches"][0]["id"]],
            },
        )
        assert applied["topic_chapters_invalidated"] is True
        assert "Neptune" in applied["segments"][0]["text"]
        assert json.loads(transcript_path.read_text(encoding="utf-8"))["topic_chapters"] is None
        replaced = _json_request(f"{base_url}/api/topic-chapters")["chapters"]
        assert "Neptune" in replaced[0]["title"]

        undone = _json_request(f"{base_url}/api/undo", {})
        assert undone["undone"] is True
        assert undone["topic_chapters_invalidated"] is True
        assert undone["segments"][0]["text"] == segments[0]["text"]
        assert json.loads(transcript_path.read_text(encoding="utf-8"))["topic_chapters"] is None
        restored = _json_request(f"{base_url}/api/topic-chapters")["chapters"]
        assert restored == original
