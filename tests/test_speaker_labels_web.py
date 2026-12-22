"""发言人标注的 HTTP 保存、恢复与导出冒烟验证。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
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


def _json_request(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload else None,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request) as response:
        return json.loads(response.read())


def test_speaker_labels_survive_restart_and_export_corrected_text(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0.0, "end": 1.0, "text": "开场", "speaker": None},
        {"start": 1.0, "end": 3.0, "text": "校对后的甲方发言", "speaker": "甲方"},
        {"start": 3.0, "end": 7.0, "text": "乙方确认", "speaker": "乙方"},
        {"start": 7.0, "end": 7.5, "text": "补充", "speaker": "甲方"},
    ]

    with _serve_record(transcript_path) as base_url:
        saved = _json_request(
            f"{base_url}/api/transcript/save",
            {"segments": segments, "speakers": ["甲方", "乙方"]},
        )
        assert saved["speakers"] == ["甲方", "乙方"]
        summary = {row["speaker"]: row for row in saved["speaker_summary"]}
        assert summary["甲方"]["duration_seconds"] == 2.5
        assert summary["乙方"]["duration_seconds"] == 4.0
        assert summary[None]["duration_seconds"] == 1.0

    audio_name = "audio-0123456789abcdef0123456789abcdef.wav"
    audio_bytes = b"0123456789"
    (tmp_path / audio_name).write_bytes(audio_bytes)
    stored_record = json.loads(transcript_path.read_text(encoding="utf-8"))
    stored_record["audio_source"] = audio_name
    stored_record["audio_duration"] = 7.5
    transcript_path.write_text(
        json.dumps(stored_record, ensure_ascii=False), encoding="utf-8"
    )

    # A new HTTP server instance reads the same on-disk meeting record.
    with _serve_record(transcript_path) as base_url:
        restored = _json_request(f"{base_url}/api/transcript")
        assert restored["segments"] == segments
        assert restored["speakers"] == ["甲方", "乙方"]
        assert restored["audio_available"] is True

        audio_request = Request(f"{base_url}/api/audio", headers={"Range": "bytes=2-5"})
        with urlopen(audio_request) as response:
            assert response.status == 206
            assert response.headers["Content-Range"] == "bytes 2-5/10"
            assert response.read() == audio_bytes[2:6]

        by_speaker = _json_request(
            f"{base_url}/api/transcript?{urlencode({'speaker': '甲方'})}"
        )
        assert [segment["text"] for segment in by_speaker["segments"]] == [
            "校对后的甲方发言",
            "补充",
        ]
        assert {row["speaker"]: row["duration_seconds"] for row in by_speaker[
            "speaker_summary"
        ]}["甲方"] == 2.5

        unlabelled = _json_request(
            f"{base_url}/api/transcript?{urlencode({'speaker': ''})}"
        )
        assert [segment["text"] for segment in unlabelled["segments"]] == ["开场"]
        assert unlabelled["speaker_summary"] == [
            {"speaker": None, "count": 1, "duration_seconds": 1.0}
        ]

        for format_name in ("markdown", "txt"):
            request = Request(
                f"{base_url}/api/export",
                data=json.dumps({"format": format_name}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request) as response:
                content = response.read().decode("utf-8")
            assert "00:00:01:000–00:00:03:000" in content
            assert "甲方：校对后的甲方发言" in content
            assert "未标注：开场" in content

        with urlopen(f"{base_url}/static/app.js") as response:
            app_script = response.read().decode("utf-8")
        assert "restoreSavedPlayer(result.meeting_name)" in app_script
        assert "activePlayer.src = meetingRequestUrl('/api/audio')" in app_script


def test_static_app_resources_are_not_cached(tmp_path: Path) -> None:
    with _serve_record(tmp_path / "transcript.json") as base_url:
        for path in ("/", "/static/app.js"):
            with urlopen(f"{base_url}{path}") as response:
                assert response.headers["Cache-Control"] == "no-store"


def test_saved_transcript_correction_survives_search_and_markdown_export(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = [
        {"start": 5.0, "end": 7.0, "text": "待校对的原文", "speaker": "甲方"},
        {"start": 1.0, "end": 3.0, "text": "乙方确认", "speaker": "乙方"},
    ]
    corrected = [
        {**original[0], "text": "校对后的甲方发言"},
        original[1],
    ]

    with _serve_record(transcript_path) as base_url:
        _json_request(f"{base_url}/api/transcript/save", {"segments": original})
        saved = _json_request(f"{base_url}/api/transcript/save", {"segments": corrected})
        assert saved["segments"] == corrected

    with _serve_record(transcript_path) as base_url:
        restored = _json_request(f"{base_url}/api/transcript")
        assert restored["segments"] == corrected

        old_text = _json_request(f"{base_url}/api/search", {"query": "待校对的原文"})
        corrected_text = _json_request(
            f"{base_url}/api/search", {"query": "校对后的甲方发言"}
        )
        assert old_text["count"] == 0
        assert corrected_text["results"][0] == {
            **corrected_text["results"][0],
            "segment_index": 0,
            "start": 5.0,
            "end": 7.0,
            "speaker": "甲方",
            "text": "校对后的甲方发言",
        }

        request = Request(
            f"{base_url}/api/export",
            data=json.dumps({"format": "markdown"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request) as response:
            markdown = response.read().decode("utf-8")
        assert markdown == (
            "# 未命名会议\n\n"
            "**00:00:05:000–00:00:07:000** 甲方：校对后的甲方发言\n\n"
            "**00:00:01:000–00:00:03:000** 乙方：乙方确认\n"
        )


def test_speaker_summaries_normalize_labels_and_filter_consistently(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0.0, "end": 1.0, "text": "甲方开场", "speaker": " 甲方 "},
        {"start": 1.0, "end": 3.0, "text": "乙方意见", "speaker": "乙方"},
        {"start": 3.0, "end": 3.5, "text": "甲方补充", "speaker": " 甲方 "},
        {"start": 3.5, "end": 4.5, "text": "未标注", "speaker": None},
    ]

    with _serve_record(transcript_path) as base_url:
        saved = _json_request(
            f"{base_url}/api/transcript/save",
            {"segments": segments, "speakers": [" 甲方 ", "乙方", "丙方"]},
        )
        assert saved["speakers"] == ["甲方", "乙方", "丙方"]

        full = _json_request(f"{base_url}/api/transcript")
        summary = {row["speaker"]: row for row in full["speaker_summary"]}
        stats = {row["speaker"]: row for row in full["speaker_stats"]}
        assert summary == {
            "甲方": {"speaker": "甲方", "count": 2, "duration_seconds": 1.5},
            "乙方": {"speaker": "乙方", "count": 1, "duration_seconds": 2.0},
            "丙方": {"speaker": "丙方", "count": 0, "duration_seconds": 0.0},
            None: {"speaker": None, "count": 1, "duration_seconds": 1.0},
        }
        for speaker, row in summary.items():
            assert {
                "speaker": stats[speaker]["speaker"],
                "count": stats[speaker]["count"],
                "duration_seconds": stats[speaker]["duration_seconds"],
            } == row

        by_padded_name = _json_request(
            f"{base_url}/api/transcript?{urlencode({'speaker': ' 甲方 '})}"
        )
        assert [segment["text"] for segment in by_padded_name["segments"]] == [
            "甲方开场",
            "甲方补充",
        ]
        assert by_padded_name["speaker_summary"] == [summary["甲方"]]
        assert by_padded_name["speaker_stats"] == [
            {
                **stats["甲方"],
                "duration_share": 1.0,
                "count_share": 1.0,
            }
        ]

        unlabelled = _json_request(
            f"{base_url}/api/transcript?{urlencode({'speaker': ''})}"
        )
        assert unlabelled["speaker_summary"] == [summary[None]]
        assert unlabelled["speaker_stats"] == [
            {
                **stats[None],
                "duration_share": 1.0,
                "count_share": 1.0,
            }
        ]
