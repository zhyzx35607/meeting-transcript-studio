"""真实本地 HTTP 服务器上的字幕导入回归测试。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import pytest

from meeting_transcript_studio import web


@contextmanager
def _serve(
    *, data_dir: Path | None = None, transcript_path: Path | None = None
) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    if data_dir is None:
        assert transcript_path is not None
        server.transcript_path = transcript_path
    else:
        server.data_dir = data_dir
        server.transcript_path = data_dir / "transcript.json"
        server.meeting_locks = {}
        server.meeting_locks_lock = threading.Lock()
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _opener():
    return build_opener(HTTPCookieProcessor(CookieJar()))


def _multipart_request(base_url: str, filename: str, content: bytes) -> Request:
    boundary = "subtitle-import-test"
    body = (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        + content
        + f"\r\n--{boundary}--\r\n".encode("ascii")
    )
    return Request(
        f"{base_url}/api/transcribe",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )


def _post_json(opener, url: str, payload: dict[str, object]) -> dict[str, Any]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(request) as response:
        return json.loads(response.read())


def _get_json(opener, url: str) -> dict[str, Any]:
    with opener.open(url) as response:
        return json.loads(response.read())


def _request_error(opener, request: Request) -> tuple[int, dict[str, Any]]:
    with pytest.raises(HTTPError) as raised:
        opener.open(request)
    error = raised.value
    return error.code, json.loads(error.read())


SRT_CONTENT = (
    "1\n00:00:01,250 --> 00:00:03,500\n李伟：请周五前提交结果。\n\n"
    "2\n00:00:04,000 --> 00:00:05,000\n未标注的第二句。\n"
).encode()
VTT_CONTENT = (
    "WEBVTT\n\n"
    "cue-1\n00:01.125 --> 00:03.500 align:start\n"
    "<v Alice>Hello &amp; <b>world</b></v>\n\n"
    "00:00:04.000 --> 00:00:05.000\nSpeaker：Plain text\n"
).encode()


@pytest.mark.parametrize(
    ("filename", "content", "expected"),
    [
        (
            "meeting.srt",
            SRT_CONTENT,
            [
                {
                    "start": 1.25,
                    "end": 3.5,
                    "text": "请周五前提交结果。",
                    "speaker": "李伟",
                },
                {"start": 4.0, "end": 5.0, "text": "未标注的第二句。", "speaker": None},
            ],
        ),
        (
            "meeting.vtt",
            VTT_CONTENT,
            [
                {"start": 1.125, "end": 3.5, "text": "Hello & world", "speaker": "Alice"},
                {"start": 4.0, "end": 5.0, "text": "Plain text", "speaker": "Speaker"},
            ],
        ),
    ],
)
def test_subtitle_upload_uses_parser_without_asr_or_audio_probe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    content: bytes,
    expected: list[dict[str, object]],
) -> None:
    data_dir = tmp_path / "studio"

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("字幕导入不应调用音频转写或时长探测")

    monkeypatch.setattr(web, "transcribe_audio", forbidden)
    monkeypatch.setattr(web, "probe_duration", forbidden)
    opener = _opener()

    with _serve(data_dir=data_dir) as base_url:
        with opener.open(_multipart_request(base_url, filename, content)) as response:
            imported = json.loads(response.read())

        assert imported["segments"] == expected
        assert imported["audio_available"] is False
        assert imported["meeting_name"] == filename
        assert imported["meeting_id"]
        meeting_id = imported["meeting_id"]
        transcript_path = data_dir / "meetings" / meeting_id / "transcript.json"
        record = json.loads(transcript_path.read_text(encoding="utf-8"))
        assert record["audio_source"] is None
        assert record["audio_duration"] is None
        assert record["meeting_name"] == filename
        assert record["meeting_date"] == date.today().isoformat()

        transcript = _get_json(opener, f"{base_url}/api/transcript")
        assert transcript["meeting_id"] == meeting_id
        assert transcript["audio_available"] is False
        assert transcript["segments"] == expected

        with pytest.raises(HTTPError) as audio_error:
            opener.open(f"{base_url}/api/audio")
        assert audio_error.value.code == 404
        assert json.loads(audio_error.value.read())["error"]


def test_configured_import_preserves_other_meeting_files_and_recovers_after_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "studio"
    old_id = "0123456789abcdef0123456789abcdef"
    old_dir = data_dir / "meetings" / old_id
    old_dir.mkdir(parents=True)
    old_record = {
        "segments": [{"start": 0, "end": 1, "text": "旧录音", "speaker": "旧人"}],
        "speakers": ["旧人"],
        "speaker_colors": {"旧人": "#123456"},
        "audio_source": "audio-abcdefabcdefabcdefabcdefabcdefab.wav",
        "audio_duration": 12.0,
        "meeting_name": "旧会议",
        "meeting_date": "2025-01-02",
    }
    (old_dir / "transcript.json").write_text(
        json.dumps(old_record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    media_path = old_dir / old_record["audio_source"]
    media_path.write_bytes(b"old audio bytes")
    action_items_path = old_dir / "action_items.json"
    decisions_path = old_dir / "decisions.json"
    action_items_path.write_bytes(b'{"items":[{"id":"old"}]}\n')
    decisions_path.write_bytes(b'{"decisions":[{"id":"old"}]}\n')
    old_bytes = {
        path: path.read_bytes()
        for path in (old_dir / "transcript.json", media_path, action_items_path, decisions_path)
    }

    monkeypatch.setattr(web, "transcribe_audio", lambda *_args: (_ for _ in ()).throw(AssertionError()))
    monkeypatch.setattr(web, "probe_duration", lambda *_args: (_ for _ in ()).throw(AssertionError()))
    opener = _opener()
    with _serve(data_dir=data_dir) as base_url:
        imported = json.loads(
            opener.open(_multipart_request(base_url, "new.srt", SRT_CONTENT)).read()
        )
        new_id = imported["meeting_id"]
        assert new_id != old_id
        assert all(path.read_bytes() == contents for path, contents in old_bytes.items())

        edited_segments = [
            {"start": 1.25, "end": 3.5, "text": "已编辑", "speaker": "编辑者"},
        ]
        saved = _post_json(
            opener,
            f"{base_url}/api/transcript/save",
            {"segments": edited_segments, "speakers": ["编辑者"]},
        )
        assert saved["segments"] == edited_segments
        exported_srt = _post_json(opener, f"{base_url}/api/export", {"format": "json"})
        assert exported_srt == {"segments": edited_segments} or exported_srt == edited_segments

        # The export endpoint returns a download body, so verify the subtitle form separately.
        srt_request = Request(
            f"{base_url}/api/export",
            data=b'{"format":"srt"}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(srt_request) as response:
            assert "编辑者：已编辑" in response.read().decode("utf-8")

        listed = _get_json(opener, f"{base_url}/api/meetings")
        assert {item["id"] for item in listed["meetings"]} == {old_id, new_id}

    # A new server object must read the edited meeting from the same data directory.
    restarted_opener = _opener()
    with _serve(data_dir=data_dir) as restarted_url:
        listed = _get_json(restarted_opener, f"{restarted_url}/api/meetings")
        assert {item["id"] for item in listed["meetings"]} == {old_id, new_id}
        selected = _post_json(
            restarted_opener,
            f"{restarted_url}/api/meetings/select",
            {"meeting_id": new_id},
        )
        assert selected["meeting_id"] == new_id
        transcript = _get_json(restarted_opener, f"{restarted_url}/api/transcript")
        assert transcript["meeting_id"] == new_id
        assert transcript["segments"] == edited_segments
        minutes = _get_json(restarted_opener, f"{restarted_url}/api/minutes")
        assert minutes["meeting_name"] == "new.srt"
        assert minutes["segments"] == edited_segments


def test_malformed_subtitle_upload_returns_400_without_changing_selection_or_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "studio"
    monkeypatch.setattr(web, "transcribe_audio", lambda *_args: (_ for _ in ()).throw(AssertionError()))
    monkeypatch.setattr(web, "probe_duration", lambda *_args: (_ for _ in ()).throw(AssertionError()))
    opener = _opener()

    with _serve(data_dir=data_dir) as base_url:
        imported = json.loads(
            opener.open(_multipart_request(base_url, "valid.srt", SRT_CONTENT)).read()
        )
        meeting_id = imported["meeting_id"]
        meeting_dir = data_dir / "meetings" / meeting_id
        before = {
            path: path.read_bytes()
            for path in meeting_dir.iterdir()
            if path.is_file()
        }
        before_meetings = _get_json(opener, f"{base_url}/api/meetings")
        before_transcript = _get_json(opener, f"{base_url}/api/transcript")

        code, error = _request_error(
            opener,
            _multipart_request(base_url, "broken.srt", b"1\nnot a timing line\ntext\n"),
        )
        assert code == 400
        assert error["error"]
        assert _get_json(opener, f"{base_url}/api/meetings") == before_meetings
        assert _get_json(opener, f"{base_url}/api/transcript") == before_transcript
        assert {
            path: path.read_bytes()
            for path in meeting_dir.iterdir()
            if path.is_file()
        } == before


def test_legacy_server_keeps_root_record_and_rolls_back_failed_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    transcript_path = tmp_path / "transcript.json"
    monkeypatch.setattr(web, "transcribe_audio", lambda *_args: (_ for _ in ()).throw(AssertionError()))
    monkeypatch.setattr(web, "probe_duration", lambda *_args: (_ for _ in ()).throw(AssertionError()))
    opener = _opener()

    with _serve(transcript_path=transcript_path) as base_url:
        imported = json.loads(
            opener.open(_multipart_request(base_url, "legacy.srt", SRT_CONTENT)).read()
        )
        assert imported["meeting_id"] == "legacy"
        before = transcript_path.read_bytes()
        code, error = _request_error(
            opener,
            _multipart_request(base_url, "broken.vtt", b"WEBVTT\n\nnot a cue\n"),
        )
        assert code == 400
        assert error["error"]
        assert transcript_path.read_bytes() == before
        assert _get_json(opener, f"{base_url}/api/transcript")["meeting_id"] == "legacy"
