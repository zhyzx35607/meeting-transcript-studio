"""HTTP coverage for current-meeting search and selected transcript excerpts."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import pytest

from meeting_transcript_studio import web


@contextmanager
def _serve(data_dir: Path) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.data_dir = data_dir
    server.transcript_path = data_dir / "transcript.json"
    server.transcript_lock = threading.RLock()
    server.meeting_locks = {}
    server.meeting_locks_lock = threading.Lock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _multipart_request(base_url: str, filename: str, content: bytes) -> Request:
    boundary = "search-excerpt-test"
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


def _post_json(opener, url: str, payload: dict[str, object]) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(request) as response:
        return json.loads(response.read())


def test_subtitle_search_and_selected_markdown_excerpt_without_audio(tmp_path: Path) -> None:
    first_subtitles = (
        "1\n00:00:01,000 --> 00:00:02,500\n林然：Aurora 方案已确认。\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\n周宁：仅用于摘录的中间内容。\n\n"
        "3\n00:00:06,000 --> 00:00:07,250\n李伟：Aurora 决定已经确认。\n\n"
        "4\n00:00:08,000 --> 00:00:09,000\n赵敏：未选择的尾部内容。\n"
    ).encode()
    second_subtitles = (
        "1\n00:00:02,000 --> 00:00:03,000\n陈晨：Aurora 只出现在另一场会议。\n"
    ).encode()
    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    with _serve(tmp_path / "studio") as base_url:
        first = json.loads(
            opener.open(_multipart_request(base_url, "产品评审.srt", first_subtitles)).read()
        )
        second = json.loads(
            opener.open(_multipart_request(base_url, "发布复盘.srt", second_subtitles)).read()
        )
        assert first["audio_available"] is False
        assert second["audio_available"] is False
        assert first["meeting_id"] != second["meeting_id"]

        selected = _post_json(
            opener,
            f"{base_url}/api/meetings/select",
            {"meeting_id": first["meeting_id"]},
        )
        assert selected["meeting_id"] == first["meeting_id"]

        search = _post_json(opener, f"{base_url}/api/search", {"query": "Aurora"})
        assert search["count"] == 2
        assert [result["text"] for result in search["results"]] == [
            "Aurora 方案已确认。",
            "Aurora 决定已经确认。",
        ]
        assert all(result["speaker"] != "陈晨" for result in search["results"])

        request = Request(
            f"{base_url}/api/audio-quote",
            data=json.dumps(
                {
                    "format": "note",
                    "selected_indices": [2, 0],
                    "titles": ["结论", "线索"],
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with opener.open(request) as response:
            note = response.read().decode("utf-8")
            assert response.headers["Content-Type"].startswith("text/markdown")

        assert note == (
            "# 会议音频摘录\n\n"
            "- 原会议：产品评审.srt\n\n"
            "## 选段内容\n\n"
            "### 1. 结论\n"
            "- 时间范围：00:00:06.000–00:00:07.250\n"
            "- 李伟：Aurora 决定已经确认。\n\n"
            "### 2. 线索\n"
            "- 时间范围：00:00:01.000–00:00:02.500\n"
            "- 林然：Aurora 方案已确认。\n"
        )
        assert "仅用于摘录的中间内容" not in note
        assert "未选择的尾部内容" not in note
        assert "另一场会议" not in note

        audio_request = Request(
            f"{base_url}/api/audio-quote",
            data=json.dumps(
                {"format": "m4a", "selected_indices": [2]}, ensure_ascii=False
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(HTTPError) as error:
            opener.open(audio_request)
        assert error.value.code == 400
        assert "没有可用的源录音" in json.loads(error.value.read())["error"]
