"""HTTP coverage for direct WAV excerpt exports."""

from __future__ import annotations

import hashlib
import json
import shutil
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from meeting_transcript_studio import audio_quotes, web
from meeting_transcript_studio.audio_quotes import probe_duration

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"


@pytest.fixture
def excerpt_server(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    source_path = data_dir / "audio-0123456789abcdef0123456789abcdef.wav"
    shutil.copyfile(FIXTURE, source_path)
    transcript_path = data_dir / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "recording": "source.wav",
                "audio_source": source_path.name,
                "audio_duration": 11.0,
                "meeting_name": "公开演示会议",
                "meeting_date": "2025-01-01",
                "segments": [
                    {"start": 1.0, "end": 3.0, "text": "第一段演示内容", "speaker": "甲"},
                    {"start": 6.0, "end": 9.0, "text": "第二段演示内容", "speaker": "乙"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    action_items_path = data_dir / "action_items.json"
    action_items_path.write_text('[{"id":"demo","text":"保持原样"}]', encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_port}", source_path, action_items_path
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def request_excerpt(base_url: str, start: object, end: object) -> bytes:
    request = Request(
        f"{base_url}/api/audio-quote",
        data=json.dumps({"format": "wav", "start": start, "end": end}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request) as response:
        assert response.headers["Content-Type"] == "audio/wav"
        assert response.headers["Content-Disposition"].endswith('"meeting-audio-excerpt.wav"')
        return response.read()


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="WAV excerpt export requires FFmpeg and ffprobe",
)
def test_wav_excerpt_export_preserves_meeting_files_and_returns_selected_interval(
    excerpt_server,
    tmp_path: Path,
) -> None:
    server, base_url, source_path, action_items_path = excerpt_server
    source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
    transcript_hash = hashlib.sha256(server.transcript_path.read_bytes()).hexdigest()
    action_items_hash = hashlib.sha256(action_items_path.read_bytes()).hexdigest()

    quote_bytes = request_excerpt(base_url, 6.25, 8.75)
    quote_path = tmp_path / "quote.wav"
    quote_path.write_bytes(quote_bytes)

    assert quote_bytes[:4] in {b"RIFF", b"RF64"}
    assert quote_bytes[8:12] == b"WAVE"
    assert probe_duration(quote_path) == pytest.approx(2.5, abs=0.08)
    assert hashlib.sha256(source_path.read_bytes()).hexdigest() == source_hash
    assert hashlib.sha256(server.transcript_path.read_bytes()).hexdigest() == transcript_hash
    assert hashlib.sha256(action_items_path.read_bytes()).hexdigest() == action_items_hash


def test_wav_excerpt_export_reports_missing_source_and_invalid_range(excerpt_server) -> None:
    _server, base_url, source_path, _action_items_path = excerpt_server

    for start, end, expected_message in (
        (-1, 2, "时间范围无效"),
        (10, 12, "超出音频范围"),
    ):
        request = Request(
            f"{base_url}/api/audio-quote",
            data=json.dumps({"format": "wav", "start": start, "end": end}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(HTTPError) as error:
            urlopen(request)
        assert error.value.code == 400
        assert expected_message in json.loads(error.value.read())["error"]

    source_path.unlink()
    request = Request(
        f"{base_url}/api/audio-quote",
        data=json.dumps({"format": "wav", "start": 1, "end": 2}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request)
    assert error.value.code == 400
    assert "源录音文件不存在" in json.loads(error.value.read())["error"]


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="WAV excerpt export requires FFmpeg and ffprobe",
)
def test_wav_excerpt_export_reports_missing_ffmpeg_without_returning_download(
    excerpt_server,
    monkeypatch,
) -> None:
    _server, base_url, _source_path, _action_items_path = excerpt_server
    original_run = audio_quotes.subprocess.run

    def fail_ffmpeg(command, *args, **kwargs):
        if command[0] == "ffmpeg":
            raise FileNotFoundError("ffmpeg")
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(audio_quotes.subprocess, "run", fail_ffmpeg)
    request = Request(
        f"{base_url}/api/audio-quote",
        data=json.dumps({"format": "wav", "start": 1, "end": 2}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with pytest.raises(HTTPError) as error:
        urlopen(request)
    assert error.value.code == 400
    assert "安装 FFmpeg" in json.loads(error.value.read())["error"]
