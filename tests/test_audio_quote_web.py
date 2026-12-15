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
        lambda _path: [
            {"start": 0.0, "end": 2.0, "text": "开场发言", "speaker": "甲"},
            {"start": 3.0, "end": 5.0, "text": "预算待确认", "speaker": "乙"},
            {"start": 9.0, "end": 11.0, "text": "会议结束", "speaker": "甲"},
        ],
    )
    transcript_path = tmp_path / "data" / "transcript.json"
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base_url) as response:
            page = response.read().decode("utf-8")
        assert 'id="audio-quote-panel"' in page
        assert 'id="quote-before"' in page and 'id="quote-after"' in page
        assert 'id="preview-quote"' in page and 'id="download-quote"' in page
        assert 'id="download-quote-note"' in page
        with urlopen(f"{base_url}/static/app.js") as response:
            app_script = response.read().decode("utf-8")
        assert "function selectedQuoteRange()" in app_script
        assert "fetch('/api/audio-quote'" in app_script
        assert "actionButton('下载原声', 'download-audio')" in app_script
        assert "async function downloadSegmentAudio(index, button)" in app_script
        assert "selected_indices: [index]" in app_script

        boundary = "meeting-audio-quote-smoke"
        body = (
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="short.wav"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode()
            + FIXTURE.read_bytes()
            + f"\r\n--{boundary}--\r\n".encode()
        )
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
            data=json.dumps({"start_index": -1, "end_index": 1}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(HTTPError) as error:
            urlopen(invalid)
        assert error.value.code == 400

        huge_padding = Request(
            f"{base_url}/api/audio-quote",
            data=json.dumps(
                {"start_index": 0, "end_index": 1, "before_seconds": 1 << 2048}
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(HTTPError) as error:
            urlopen(huge_padding)
        assert error.value.code == 400

        def request_quote(payload: dict[str, object]) -> tuple[bytes, str]:
            request = Request(
                f"{base_url}/api/audio-quote",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request) as response:
                return response.read(), response.headers["Content-Disposition"]

        quote_bytes, disposition = request_quote(
            {
                "start_index": 0,
                "end_index": 1,
                "before_seconds": 0.5,
                "after_seconds": 1.25,
            }
        )
        assert disposition.endswith('"quote-001-002.m4a"')
        quote_path = tmp_path / "quote.m4a"
        quote_path.write_bytes(quote_bytes)
        assert quote_bytes[4:8] == b"ftyp"
        assert probe_duration(quote_path) == pytest.approx(6.25, abs=0.15)

        note_bytes, note_disposition = request_quote(
            {"start_index": 0, "end_index": 1, "after_seconds": 1.25, "format": "note"}
        )
        note = note_bytes.decode("utf-8")
        assert note_disposition.endswith('"quote-note.txt"')
        assert "原会议：short.wav" in note
        assert str(tmp_path) not in note
        assert "00:00:00.000–00:00:06.250" in note
        assert "甲：开场发言" in note and "乙：预算待确认" in note
        assert "会议结束" not in note

        segment_audio, _ = request_quote(
            {
                "selected_indices": [1],
                "titles": ["发言2"],
                "before_seconds": 0,
                "after_seconds": 0,
                "format": "m4a",
            }
        )
        quote_path.write_bytes(segment_audio)
        assert probe_duration(quote_path) == pytest.approx(2.0, abs=0.15)

        opening_bytes, _ = request_quote({"start_index": 0, "end_index": 0, "before_seconds": 5})
        quote_path.write_bytes(opening_bytes)
        assert probe_duration(quote_path) == pytest.approx(2.0, abs=0.15)

        ending_bytes, _ = request_quote({"start_index": 2, "end_index": 2, "after_seconds": 5})
        quote_path.write_bytes(ending_bytes)
        assert probe_duration(quote_path) == pytest.approx(2.0, abs=0.15)
        assert source_path.read_bytes() == FIXTURE.read_bytes()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
