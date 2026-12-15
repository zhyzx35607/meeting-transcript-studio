"""跨会议搜索、会议切换、真实音频读取及保存后的搜索回归。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import HTTPCookieProcessor, Request, build_opener

from meeting_transcript_studio.web import TranscriptRequestHandler


@contextmanager
def _serve_meetings(data_dir: Path) -> Iterator[tuple[str, object]]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), TranscriptRequestHandler)
    server.data_dir = data_dir
    server.transcript_path = data_dir / "transcript.json"
    server.transcript_lock = threading.RLock()
    server.meeting_locks = {}
    server.meeting_locks_lock = threading.Lock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", build_opener(HTTPCookieProcessor(CookieJar()))
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _request_json(opener: object, url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with opener.open(request) as response:  # type: ignore[attr-defined]
        return json.loads(response.read())


def _request_export(opener: object, base_url: str, format_name: str) -> str:
    request = Request(
        f"{base_url}/api/export",
        data=json.dumps({"format": format_name}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(request) as response:  # type: ignore[attr-defined]
        return response.read().decode("utf-8")


def test_cross_meeting_search_selects_audio_and_tracks_saved_transcript(tmp_path: Path) -> None:
    meeting_ids = ("a" * 32, "b" * 32)
    audio_data = (b"meeting-one-audio", b"meeting-two-audio")
    for meeting_id, title, speaker, start, audio, text in (
        (meeting_ids[0], "产品评审", "林然（产品）", 12.0, audio_data[0], "下周发布 Aurora。"),
        (meeting_ids[1], "发布复盘", "周宁", 3.0, audio_data[1], "Aurora 已完成发布。"),
    ):
        meeting_dir = tmp_path / "meetings" / meeting_id
        meeting_dir.mkdir(parents=True)
        audio_name = f"audio-{'1' if meeting_id == meeting_ids[0] else '2' * 32}.wav"
        if len(audio_name.removeprefix("audio-").removesuffix(".wav")) != 32:
            audio_name = f"audio-{'2' * 32}.wav"
        (meeting_dir / audio_name).write_bytes(audio)
        (meeting_dir / "transcript.json").write_text(
            json.dumps(
                {
                    "segments": [{"start": start, "end": start + 2, "speaker": speaker, "text": text}],
                    "speakers": [speaker],
                    "meeting_name": title,
                    "meeting_date": "2026-04-10",
                    "audio_source": audio_name,
                    "audio_duration": 20,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    with _serve_meetings(tmp_path) as (base_url, opener):
        search = _request_json(opener, f"{base_url}/api/search/all", {"query": "Aurora"})
        results = search["results"]
        assert len(results) == 2
        assert results[0]["context"] == "下周发布 ⟦Aurora⟧。"
        assert results[0]["speaker"] == "林然（产品）"
        assert results[0]["meeting_id"] == meeting_ids[0]

        selected = _request_json(
            opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[1]}
        )
        assert selected["meeting_id"] == meeting_ids[1]
        transcript = _request_json(opener, f"{base_url}/api/transcript")
        assert transcript["meeting_name"] == "发布复盘"
        assert transcript["segments"][0]["speaker"] == "周宁"

        with opener.open(f"{base_url}/api/audio") as response:  # type: ignore[attr-defined]
            assert response.headers["Cache-Control"] == "private, no-store"
            assert response.read() == audio_data[1]

        edited = [{"start": 3.0, "end": 5.0, "speaker": "周宁", "text": "Aurora 发布已完成。"}]
        _request_json(
            opener,
            f"{base_url}/api/transcript/save",
            {"segments": edited, "speakers": ["周宁"]},
        )
        old_term = _request_json(opener, f"{base_url}/api/search/all", {"query": "完成发布"})
        new_term = _request_json(opener, f"{base_url}/api/search/all", {"query": "发布已完成"})
        assert old_term["count"] == 0
        assert new_term["count"] == 1
        assert new_term["results"][0]["meeting_id"] == meeting_ids[1]

        _request_json(
            opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[0]}
        )
        first_preview = _request_json(
            opener,
            f"{base_url}/api/replace/preview",
            {"find": "Aurora", "replacement": "Aster"},
        )
        assert first_preview["count"] == 1
        assert first_preview["matches"][0]["before"] == "下周发布 Aurora。"

        _request_json(
            opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[1]}
        )
        second_preview = _request_json(
            opener,
            f"{base_url}/api/replace/preview",
            {"find": "Aurora", "replacement": "Aster"},
        )
        assert second_preview["count"] == 1
        assert second_preview["matches"][0]["before"] == "Aurora 发布已完成。"
        applied = _request_json(
            opener,
            f"{base_url}/api/replace/apply",
            {
                "find": "Aurora",
                "replacement": "Aster",
                "selected": [second_preview["matches"][0]["id"]],
            },
        )
        assert applied["replaced"] == 1
        assert applied["segments"] == [
            {"start": 3.0, "end": 5.0, "speaker": "周宁", "text": "Aster 发布已完成。"}
        ]

        _request_json(
            opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[0]}
        )
        first_transcript = _request_json(opener, f"{base_url}/api/transcript")
        assert first_transcript["segments"] == [
            {"start": 12.0, "end": 14.0, "speaker": "林然（产品）", "text": "下周发布 Aurora。"}
        ]

        _request_json(
            opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[1]}
        )
        second_transcript = _request_json(opener, f"{base_url}/api/transcript")
        assert second_transcript["segments"] == applied["segments"]
        srt = _request_export(opener, base_url, "srt")
        assert "00:00:03,000 --> 00:00:05,000\n周宁：Aster 发布已完成。" in srt
        vtt = _request_export(opener, base_url, "vtt")
        assert vtt.startswith("WEBVTT\n\n")
        assert "00:00:03.000 --> 00:00:05.000\n周宁：Aster 发布已完成。" in vtt


def test_transcript_save_uses_explicit_meeting_when_cookie_points_elsewhere(tmp_path: Path) -> None:
    meeting_ids = ("e" * 32, "f" * 32)
    original_segments = []
    for index, meeting_id in enumerate(meeting_ids):
        segments = [
            {
                "start": float(index),
                "end": float(index + 1),
                "speaker": f"发言人{index}",
                "text": f"会议 {index} 的原始内容。",
            }
        ]
        original_segments.append(segments)
        meeting_dir = tmp_path / "meetings" / meeting_id
        meeting_dir.mkdir(parents=True)
        (meeting_dir / "transcript.json").write_text(
            json.dumps(
                {
                    "segments": segments,
                    "speakers": [f"发言人{index}"],
                    "meeting_name": f"会议{index}",
                    "meeting_date": "2026-04-10",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    with _serve_meetings(tmp_path) as (base_url, opener):
        _request_json(opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[1]})
        edited_segments = [
            {
                "start": 0.0,
                "end": 1.0,
                "speaker": "发言人0",
                "text": "会议 A 的延迟保存内容。",
            }
        ]
        _request_json(
            opener,
            f"{base_url}/api/transcript/save",
            {
                "meeting_id": meeting_ids[0],
                "segments": edited_segments,
                "speakers": ["发言人0"],
            },
        )

        _request_json(opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[0]})
        assert _request_json(opener, f"{base_url}/api/transcript")["segments"] == edited_segments
        _request_json(opener, f"{base_url}/api/meetings/select", {"meeting_id": meeting_ids[1]})
        assert _request_json(opener, f"{base_url}/api/transcript")["segments"] == original_segments[1]


def test_cross_meeting_search_includes_segments_without_valid_timestamps(tmp_path: Path) -> None:
    meeting_ids = ("c" * 32, "d" * 32)
    records = (
        {
            "meeting_name": "旧会议",
            "meeting_date": "2026-04-10",
            "segments": [{"text": "缺少时间戳的旧记录", "speaker": "林然"}],
        },
        {
            "meeting_name": "格式异常的会议",
            "meeting_date": "2026-04-11",
            "segments": [
                {"start": "unknown", "end": 3, "text": "无效开始时间", "speaker": "周宁"}
            ],
        },
    )
    for meeting_id, record in zip(meeting_ids, records, strict=True):
        meeting_dir = tmp_path / "meetings" / meeting_id
        meeting_dir.mkdir(parents=True)
        (meeting_dir / "transcript.json").write_text(
            json.dumps(record, ensure_ascii=False), encoding="utf-8"
        )

    with _serve_meetings(tmp_path) as (base_url, opener):
        meetings = _request_json(opener, f"{base_url}/api/meetings")
        assert [meeting["id"] for meeting in meetings["meetings"]] == list(meeting_ids)

        search = _request_json(opener, f"{base_url}/api/search/all", {"query": "时间"})
        assert search["count"] == 2
        assert [result["meeting_id"] for result in search["results"]] == list(meeting_ids)
        assert all(result["start"] is None for result in search["results"])
        assert all(result["timestamp_available"] is False for result in search["results"])
        assert all(result["timestamp_message"] for result in search["results"])
