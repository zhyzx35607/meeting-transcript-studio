"""批量纠词的保存、恢复与字幕导出冒烟验证。"""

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


def _request(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    request = Request(
        url,
        data=(
            json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        ),
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def test_batch_correction_survives_restart_exports_and_undoes(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = [
        {"start": 0.0, "end": 1.2, "text": "Orion 将于周五上线。", "speaker": "林青"},
        {"start": 1.3, "end": 3.0, "text": "Orion 已获 Orion 团队确认。", "speaker": "周宁"},
    ]
    save_request = {"segments": original, "speakers": ["林青", "周宁"]}

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", save_request)
        preview = _request(
            f"{base_url}/api/replace/preview",
            {"find": "Orion", "replacement": "天枢"},
        )
        matches = preview["matches"]
        assert preview["count"] == 3
        assert [match["before"] for match in matches] == [
            original[0]["text"],
            original[1]["text"],
            original[1]["text"],
        ]
        assert [match["after"] for match in matches] == [
            "天枢 将于周五上线。",
            "天枢 已获 Orion 团队确认。",
            "Orion 已获 天枢 团队确认。",
        ]

        selected_ids = [match["id"] for match in matches[:-1]]
        applied = _request(
            f"{base_url}/api/replace/apply",
            {"find": "Orion", "replacement": "天枢", "selected": selected_ids},
        )
        updated = applied["segments"]
        assert applied["replaced"] == 2
        assert [segment["text"] for segment in updated] == [
            "天枢 将于周五上线。",
            "天枢 已获 Orion 团队确认。",
        ]
        assert [(segment["start"], segment["end"], segment["speaker"]) for segment in updated] == [
            (segment["start"], segment["end"], segment["speaker"]) for segment in original
        ]

    with _serve_record(transcript_path) as base_url:
        restored = _request(f"{base_url}/api/transcript")
        assert restored["segments"] == updated
        assert restored["can_undo"] is True

        request = Request(
            f"{base_url}/api/export",
            data=json.dumps({"format": "srt"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            srt = response.read().decode("utf-8")
            assert response.headers["Content-Disposition"].endswith('filename="transcript.srt"')
        assert "00:00:00,000 --> 00:00:01,200\n林青：天枢 将于周五上线。" in srt
        assert "00:00:01,300 --> 00:00:03,000\n周宁：天枢 已获 Orion 团队确认。" in srt

        undone = _request(f"{base_url}/api/undo", {})
        assert undone["undone"] is True
        assert undone["segments"] == original
        assert _request(f"{base_url}/api/transcript")["can_undo"] is False


def test_undo_preserves_later_edits_and_manual_term_rewrite(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = [
        {"start": 0.0, "end": 1.2, "text": "Orion 项目已确认", "speaker": "林青"},
        {"start": 1.3, "end": 3.0, "text": "Orion 团队负责。", "speaker": "周宁"},
    ]

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": original})
        preview = _request(
            f"{base_url}/api/replace/preview",
            {"find": "Orion", "replacement": "天枢"},
        )
        applied = _request(
            f"{base_url}/api/replace/apply",
            {
                "find": "Orion",
                "replacement": "天枢",
                "selected": [match["id"] for match in preview["matches"]],
            },
        )

        edited = [dict(segment) for segment in applied["segments"]]
        edited[0]["text"] = "天枢 项目已确认，下周跟进"
        edited[1]["text"] = "北辰 团队负责。"
        _request(f"{base_url}/api/transcript/save", {"segments": edited})

        undone = _request(f"{base_url}/api/undo", {})
        assert [segment["text"] for segment in undone["segments"]] == [
            "Orion 项目已确认，下周跟进",
            "北辰 团队负责。",
        ]
        assert [
            (segment["start"], segment["end"], segment["speaker"]) for segment in undone["segments"]
        ] == [(segment["start"], segment["end"], segment["speaker"]) for segment in original]


def test_empty_replacement_can_be_undone_after_deleting_entire_segment(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = [{"start": 0.0, "end": 1.2, "text": "Orion", "speaker": "林青"}]

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": original})
        preview = _request(
            f"{base_url}/api/replace/preview",
            {"find": "Orion", "replacement": ""},
        )
        assert preview["count"] == 1
        applied = _request(
            f"{base_url}/api/replace/apply",
            {"find": "Orion", "replacement": "", "selected": [preview["matches"][0]["id"]]},
        )
        assert applied["segments"][0]["text"] == ""

        undone = _request(f"{base_url}/api/undo", {})
        assert undone["undone"] is True
        assert undone["segments"] == original
