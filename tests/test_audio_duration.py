"""Media duration and formal uploads do not require system ffprobe."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import wave
from contextlib import nullcontext
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request, urlopen

import pytest

from meeting_transcript_studio import audio_quotes, web

FIXTURES = Path(__file__).parent / "fixtures"


def _forbid_subprocess(*args: object, **kwargs: object) -> None:
    raise AssertionError("Duration probing must not invoke a system media command")


@pytest.mark.parametrize("filename", ["short.wav", "search-and-correction.wav"])
def test_real_audio_duration_without_system_ffprobe(filename: str, monkeypatch) -> None:
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(audio_quotes.subprocess, "run", _forbid_subprocess)
    fixture = FIXTURES / filename
    with wave.open(str(fixture), "rb") as audio:
        expected = audio.getnframes() / audio.getframerate()

    assert audio_quotes.probe_duration(fixture) == pytest.approx(expected)


def test_invalid_media_without_system_ffprobe_is_rejected(tmp_path: Path, monkeypatch) -> None:
    invalid_media = tmp_path / "invalid.wav"
    invalid_media.write_bytes(b"This is not a media file.")
    monkeypatch.setenv("PATH", "")

    with pytest.raises(audio_quotes.AudioQuoteError, match="无法读取音视频时长"):
        audio_quotes.probe_duration(invalid_media)


@pytest.mark.parametrize("duration", [None, 0, -1, float("nan"), float("inf")])
def test_unavailable_pyav_duration_retains_ffprobe_fallback(duration: float | None, monkeypatch):
    container = SimpleNamespace(duration=duration)
    pyav = SimpleNamespace(
        open=lambda _path: nullcontext(container),
        time_base=1_000_000,
        FFmpegError=RuntimeError,
    )
    monkeypatch.setitem(sys.modules, "av", pyav)
    calls: list[list[str]] = []

    def run(command: list[str], **_options: object) -> SimpleNamespace:
        calls.append(command)
        return SimpleNamespace(stdout="11.0\n")

    monkeypatch.setattr(audio_quotes.subprocess, "run", run)

    assert audio_quotes.probe_duration(FIXTURES / "short.wav") == 11.0
    assert len(calls) == 1
    assert calls[0][0] == "ffprobe"


def test_unavailable_pyav_retains_ffprobe_fallback(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "av", None)
    monkeypatch.setattr(
        audio_quotes.subprocess, "run", lambda *_args, **_kwargs: SimpleNamespace(stdout="11.0")
    )

    assert audio_quotes.probe_duration(FIXTURES / "short.wav") == 11.0


def test_pyav_decode_failure_retains_ffprobe_fallback(monkeypatch) -> None:
    class DecodeError(Exception):
        pass

    def open_audio(_path: str):
        raise DecodeError("Unsupported media")

    monkeypatch.setitem(
        sys.modules, "av", SimpleNamespace(open=open_audio, FFmpegError=DecodeError)
    )
    monkeypatch.setattr(
        audio_quotes.subprocess, "run", lambda *_args, **_kwargs: SimpleNamespace(stdout="11.0")
    )

    assert audio_quotes.probe_duration(FIXTURES / "short.wav") == 11.0


@pytest.mark.parametrize("stdout", ["", "not a duration", "nan", "inf", "0", "-1"])
def test_unreadable_duration_still_reports_an_error(stdout: str, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "av", None)
    monkeypatch.setattr(
        audio_quotes.subprocess, "run", lambda *_args, **_kwargs: SimpleNamespace(stdout=stdout)
    )

    with pytest.raises(audio_quotes.AudioQuoteError):
        audio_quotes.probe_duration(FIXTURES / "short.wav")


def test_missing_duration_tools_still_report_an_error(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "av", None)

    def run(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess:
        raise FileNotFoundError("ffprobe is unavailable")

    monkeypatch.setattr(audio_quotes.subprocess, "run", run)

    with pytest.raises(audio_quotes.AudioQuoteError, match="无法读取音视频时长"):
        audio_quotes.probe_duration(FIXTURES / "short.wav")


def test_formal_audio_upload_persists_real_duration_without_ffprobe(
    tmp_path: Path, monkeypatch
) -> None:
    segments = [{"start": 0.0, "end": 2.0, "text": "Fixture transcript", "speaker": None}]
    monkeypatch.setattr(web, "transcribe_audio", lambda _path: segments)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(audio_quotes.subprocess, "run", _forbid_subprocess)
    transcript_path = tmp_path / "meeting-data" / "transcript.json"
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    boundary = "duration-without-ffprobe"
    fixture = FIXTURES / "short.wav"
    body = (
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="short.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode()
        + fixture.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = Request(
        f"http://127.0.0.1:{server.server_port}/api/transcribe",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urlopen(request) as response:
            result = json.loads(response.read())
        assert result["segments"] == segments
        assert result["audio_available"] is True
        record = json.loads(transcript_path.read_text(encoding="utf-8"))
        assert record["audio_duration"] == pytest.approx(11.0)
        assert record["audio_duration"] > segments[-1]["end"]
        assert record["segments"] == segments
        assert (transcript_path.parent / record["audio_source"]).read_bytes() == fixture.read_bytes()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
