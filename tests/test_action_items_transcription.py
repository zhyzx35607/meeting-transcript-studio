"""新会议转写与旧行动项关联的 HTTP 冒烟测试。"""

from __future__ import annotations

import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from meeting_transcript_studio import web

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"


def test_new_transcription_clears_only_the_previous_meetings_action_items(
    tmp_path: Path, monkeypatch
) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    transcript_path.parent.mkdir()
    transcript_path.write_text(
        json.dumps(
            {
                "segments": [{"start": 0, "end": 1, "text": "旧会议内容", "speaker": "甲"}],
                "speakers": ["甲"],
                "meeting_name": "旧会议",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    old_items = [{"id": "old-item", "text": "旧会议行动项", "status": "open"}]
    action_items_path = transcript_path.with_name("action_items.json")
    action_items_path.write_text(json.dumps(old_items, ensure_ascii=False), encoding="utf-8")

    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    boundary = "meeting-action-items-smoke"

    def upload_audio() -> dict[str, object]:
        body = (
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="short.wav"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode()
            + FIXTURE.read_bytes()
            + f"\r\n--{boundary}--\r\n".encode()
        )
        request = Request(
            f"{base_url}/api/transcribe",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urlopen(request) as response:
            return json.loads(response.read())

    def get_action_items() -> list[dict[str, object]]:
        with urlopen(f"{base_url}/api/action-items") as response:
            return json.loads(response.read())["items"]

    try:
        def fail_transcription(_path: Path) -> list[dict[str, object]]:
            raise RuntimeError("转写失败")

        monkeypatch.setattr(web, "probe_duration", lambda _path: 11.0)
        monkeypatch.setattr(web, "transcribe_audio", fail_transcription)
        try:
            upload_audio()
        except HTTPError as error:
            assert error.code == 500
        else:
            raise AssertionError("转写失败时应返回 HTTP 500")
        assert get_action_items() == old_items

        new_segments = [{"start": 0.0, "end": 2.0, "text": "新会议内容", "speaker": "乙"}]
        monkeypatch.setattr(web, "transcribe_audio", lambda _path: new_segments)
        assert upload_audio()["segments"] == new_segments
        with urlopen(f"{base_url}/api/transcript") as response:
            assert json.loads(response.read())["segments"] == new_segments
        assert get_action_items() == []
        assert json.loads(action_items_path.read_text(encoding="utf-8")) == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
