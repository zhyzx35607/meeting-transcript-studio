"""Real-WAV HTTP smoke coverage for audio quote export."""

from __future__ import annotations

import json
import shutil
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from meeting_transcript_studio import web
from meeting_transcript_studio.audio_quotes import probe_duration

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="audio quote smoke test requires FFmpeg and ffprobe",
)
def test_uploaded_real_audio_exports_mapped_m4a_quote(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        web,
        "transcribe_audio",
        lambda _path: [{"start": 1.0, "end": 3.0, "text": "spoken excerpt"}],
    )
    transcript_path = tmp_path / "data" / "transcript.json"
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        boundary = "meeting-audio-quote-smoke"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="short.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode() + FIXTURE.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        upload = Request(
            f"{base_url}/api/transcribe",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urlopen(upload) as response:
            transcribed = json.loads(response.read())
        assert transcribed["audio_available"] is True

        with urlopen(f"{base_url}/api/transcript") as response:
            record = json.loads(response.read())
        assert record["audio_available"] is True
        with urlopen(f"{base_url}/static/audio-quote-guide.md") as response:
            assert "音频摘录说明" in response.read().decode("utf-8")
        saved = json.loads(transcript_path.read_text(encoding="utf-8"))
        source_path = transcript_path.parent / saved["audio_source"]
        assert source_path.read_bytes() == FIXTURE.read_bytes()
        assert saved["audio_duration"] == pytest.approx(11.0, abs=0.1)

        invalid = Request(
            f"{base_url}/api/audio-quote",
            data=json.dumps({"segment_index": 1}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(HTTPError) as error:
            urlopen(invalid)
        assert error.value.code == 400

        quote_request = Request(
            f"{base_url}/api/audio-quote",
            data=json.dumps(
                {"segment_index": 0, "before_seconds": 0.5, "after_seconds": 1.25}
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(quote_request) as response:
            quote_bytes = response.read()
            assert response.headers["Content-Type"] == "audio/mp4"
            assert response.headers["Content-Disposition"].endswith('"quote-001.m4a"')
        quote_path = tmp_path / "quote.m4a"
        quote_path.write_bytes(quote_bytes)
        assert quote_bytes[4:8] == b"ftyp"
        assert probe_duration(quote_path) == pytest.approx(3.75, abs=0.15)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
