"""Request-scoped progress coverage for local transcription uploads."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from meeting_transcript_studio import web
from meeting_transcript_studio.transcription import (
    ModelPreparationError,
    report_transcription_stage,
)


@contextmanager
def _serve(transcript_path: Path) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _multipart_request(base_url: str, transcription_id: str) -> Request:
    boundary = "transcription-status-test"
    content = b"fake audio"
    body = (
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="meeting.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode()
        + content
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return Request(
        f"{base_url}/api/transcribe",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "X-MTS-Transcription-Id": transcription_id,
        },
    )


def _status(base_url: str, transcription_id: str) -> dict[str, Any]:
    with urlopen(f"{base_url}/api/transcription/status?id={transcription_id}") as response:
        return json.loads(response.read())


def test_transcription_status_tracks_live_request_stages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    receive_entered = threading.Event()
    allow_receive = threading.Event()
    prepare_entered = threading.Event()
    allow_prepare = threading.Event()
    processing_audio_entered = threading.Event()
    allow_audio_processing = threading.Event()
    transcribe_entered = threading.Event()
    allow_transcribe = threading.Event()
    save_entered = threading.Event()
    allow_save = threading.Event()
    transcription_id = "a" * 32

    def receive_upload(handler, _content_length: int, directory: Path) -> tuple[Path, str]:
        upload_path = directory / "recording.wav"
        upload_path.write_bytes(b"audio")
        receive_entered.set()
        assert allow_receive.wait(timeout=5)
        return upload_path, "meeting.wav"

    def transcribe(_path: Path) -> list[dict[str, object]]:
        report_transcription_stage("preparing_model", "/models/cache")
        prepare_entered.set()
        assert allow_prepare.wait(timeout=5)
        report_transcription_stage("processing_audio", "/models/cache")
        processing_audio_entered.set()
        assert allow_audio_processing.wait(timeout=5)
        report_transcription_stage("transcribing", "/models/cache")
        transcribe_entered.set()
        assert allow_transcribe.wait(timeout=5)
        return [{"start": 0.0, "end": 1.0, "text": "完成", "speaker": None}]

    def persist(_handler, source: Path, destination: Path) -> None:
        save_entered.set()
        assert allow_save.wait(timeout=5)
        destination.write_bytes(source.read_bytes())

    monkeypatch.setattr(web.TranscriptRequestHandler, "_receive_upload", receive_upload)
    monkeypatch.setattr(web, "transcribe_audio", transcribe)
    monkeypatch.setattr(web, "probe_duration", lambda _path: 1.0)
    monkeypatch.setattr(web.TranscriptRequestHandler, "_persist_media", persist)

    with (
        _serve(tmp_path / "transcript.json") as base_url,
        ThreadPoolExecutor(max_workers=1) as executor,
    ):
        future = executor.submit(
            lambda: _upload_result(base_url, transcription_id)
        )
        assert receive_entered.wait(timeout=5)
        assert _status(base_url, transcription_id)["stage"] == "receiving_upload"
        other_status = _status(base_url, "b" * 32)
        assert other_status["stage"] == "idle"
        assert other_status["request_id"] == "b" * 32

        allow_receive.set()
        assert prepare_entered.wait(timeout=5)
        preparing = _status(base_url, transcription_id)
        assert preparing["stage"] == "preparing_model"
        assert preparing["model_path"] == "/models/cache"

        allow_prepare.set()
        assert processing_audio_entered.wait(timeout=5)
        assert _status(base_url, transcription_id)["stage"] == "processing_audio"

        allow_audio_processing.set()
        assert transcribe_entered.wait(timeout=5)
        assert _status(base_url, transcription_id)["stage"] == "transcribing"

        allow_transcribe.set()
        assert save_entered.wait(timeout=5)
        assert _status(base_url, transcription_id)["stage"] == "saving"

        allow_save.set()
        result = future.result(timeout=10)
        assert result["transcription_id"] == transcription_id
        completed = _status(base_url, transcription_id)
        assert completed["stage"] == "completed"
        assert completed["message"] == "转写和保存已完成。"


def _upload_result(base_url: str, transcription_id: str) -> dict[str, Any]:
    with urlopen(_multipart_request(base_url, transcription_id), timeout=10) as response:
        return json.loads(response.read())


def test_failed_transcription_retries_from_retained_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    transcription_id = "d" * 32
    original_audio = b"fake audio"
    upload_count = 0
    transcribed_audio: list[bytes] = []
    transcribed_paths: list[Path] = []

    receive_upload = web.TranscriptRequestHandler._receive_upload

    def count_uploads(handler, content_length: int, directory: Path) -> tuple[Path, str]:
        nonlocal upload_count
        upload_count += 1
        return receive_upload(handler, content_length, directory)

    def transcribe(path: Path) -> list[dict[str, object]]:
        transcribed_paths.append(path)
        transcribed_audio.append(path.read_bytes())
        if len(transcribed_audio) == 1:
            raise RuntimeError("temporary model failure")
        return [{"start": 0.0, "end": 1.0, "text": "完成", "speaker": None}]

    monkeypatch.setattr(web.TranscriptRequestHandler, "_receive_upload", count_uploads)
    monkeypatch.setattr(web, "transcribe_audio", transcribe)
    monkeypatch.setattr(web, "probe_duration", lambda _path: 1.0)

    with _serve(tmp_path / "transcript.json") as base_url:
        with pytest.raises(HTTPError) as raised:
            urlopen(_multipart_request(base_url, transcription_id), timeout=10)
        assert raised.value.code == 500

        retained_upload = (
            tmp_path / "transcription-retries" / transcription_id / "recording.wav"
        )
        assert retained_upload.read_bytes() == original_audio
        assert _status(base_url, transcription_id)["stage"] == "failed"

        request = Request(
            f"{base_url}/api/transcription/retry?id={transcription_id}",
            data=b"",
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read())

        assert upload_count == 1
        assert transcribed_audio == [original_audio, original_audio]
        assert transcribed_paths[1] == retained_upload
        assert result["transcription_id"] == transcription_id
        assert result["meeting_name"] == "meeting.wav"
        assert result["audio_available"] is True
        assert result["segments"][0]["text"] == "完成"
        assert _status(base_url, transcription_id)["stage"] == "completed"

        saved_record = json.loads((tmp_path / "transcript.json").read_text(encoding="utf-8"))
        assert saved_record["meeting_name"] == "meeting.wav"
        with urlopen(f"{base_url}/api/audio", timeout=10) as response:
            assert response.read() == original_audio
        assert not retained_upload.exists()


def test_invalid_upload_request_is_reported_and_has_no_retry_button(
    tmp_path: Path,
) -> None:
    transcription_id = "e" * 32
    with _serve(tmp_path / "transcript.json") as base_url:
        request = Request(
            f"{base_url}/api/transcribe",
            data=b"not multipart",
            headers={"Content-Type": "text/plain", "X-MTS-Transcription-Id": transcription_id},
        )
        with pytest.raises(HTTPError) as raised:
            urlopen(request, timeout=10)
        assert raised.value.code == 400
        assert "multipart/form-data" in raised.value.read().decode("utf-8")

        status = _status(base_url, transcription_id)
        assert status["stage"] == "failed"
        assert status["retry_available"] is False


def test_model_preparation_failure_is_available_in_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    transcription_id = "c" * 32

    def fail(_path: Path) -> list[dict[str, object]]:
        raise ModelPreparationError(
            "本地语音模型准备失败。模型路径：/missing/model。请检查网络和写入权限后重试。",
            "/missing/model",
        )

    monkeypatch.setattr(web, "transcribe_audio", fail)
    monkeypatch.setattr(web, "probe_duration", lambda _path: 1.0)
    with _serve(tmp_path / "transcript.json") as base_url:
        request = _multipart_request(base_url, transcription_id)
        with pytest.raises(HTTPError) as raised:
            urlopen(request)
        assert raised.value.code == 500
        failed = _status(base_url, transcription_id)
        assert failed["stage"] == "failed"
        assert failed["model_path"] == "/missing/model"
        assert "模型路径：/missing/model" in failed["message"]
        assert "检查网络和写入权限" in failed["message"]
