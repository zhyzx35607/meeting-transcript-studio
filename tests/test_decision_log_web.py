"""决策记录 API 的真实 HTTP 持久化冒烟测试。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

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


def _request(
    url: str, method: str = "GET", payload: dict[str, object] | None = None
) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urlopen(request) as response:
        return json.loads(response.read())


def test_decisions_preserve_source_and_survive_server_restart(tmp_path: Path) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    segments = [
        {"start": 4.2, "end": 8.6, "text": "我们决定下周发布第一版。", "speaker": "主持人"},
        {"start": 9.0, "end": 12.0, "text": "预算上限确定为十万元。", "speaker": "财务"},
    ]
    with _serve_record(transcript_path) as base_url:
        assert _request(f"{base_url}/api/decisions") == {"decisions": []}
        _request(f"{base_url}/api/transcript/save", "POST", {"segments": segments})
        first = _request(
            f"{base_url}/api/decisions", "POST",
            {"segment_index": 0, "title": "下周发布第一版", "source_text": "决定下周发布第一版"},
        )["decision"]
        second = _request(
            f"{base_url}/api/decisions", "POST",
            {"segment_index": 1, "title": "预算上限为十万元"},
        )["decision"]
        first_id = first["id"]
        edited = _request(
            f"{base_url}/api/decisions/{first_id}", "PATCH", {"title": "下周五发布第一版"},
        )["decision"]
        assert edited == {**first, "title": "下周五发布第一版"}
        assert (edited["start"], edited["end"], edited["segment_index"]) == (4.2, 8.6, 0)
        assert edited["segment_text"] == segments[0]["text"]
        assert edited["source_text"] == "决定下周发布第一版"
        renamed = _request(
            f"{base_url}/api/speakers/rename", "POST",
            {"renames": [{"from": "主持人", "to": "项目负责人"}]},
        )["segments"]
        assert _request(f"{base_url}/api/decisions")["decisions"] == [
            {**edited, "speaker": "项目负责人"}, second,
        ]

        split = [
            {**renamed[0], "text": "我们", "end": 4.8},
            {**renamed[0], "text": "决定下周发布第一版。", "start": 4.8},
            renamed[1],
        ]
        _request(f"{base_url}/api/transcript/save", "POST", {"segments": split})
        anchors = [
            {"id": first_id, "segment_index": 1, "char_start": 0,
             "char_end": len(edited["source_text"])},
            {"id": second["id"], "segment_index": 2, "char_start": 0,
             "char_end": len(second["source_text"])},
        ]
        updated = _request(
            f"{base_url}/api/decisions/reanchor", "POST", {"anchors": anchors},
        )["decisions"]
        edited, second = updated
        assert (edited["start"], edited["end"], edited["segment_index"]) == (4.8, 8.6, 1)
        assert second["segment_index"] == 2

    with _serve_record(transcript_path) as base_url:
        decisions = _request(f"{base_url}/api/decisions")["decisions"]
        assert decisions == [edited, second]
        assert edited["speaker"] == "项目负责人"
        assert edited["segment_text"] == split[1]["text"]
        assert edited["segment_text"][edited["char_start"]:edited["char_end"]] == edited["source_text"]
        deleted = _request(f"{base_url}/api/decisions/{second['id']}", "DELETE")
        assert deleted["decision"] == second
        assert _request(f"{base_url}/api/decisions")["decisions"] == [edited]

    assert json.loads((transcript_path.parent / "decisions.json").read_text("utf-8")) == [edited]


def test_decision_rejects_overflowing_source_time(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [{"start": 10**400, "end": 10**400, "text": "决定下周发布。"}]
    transcript_path.write_text(json.dumps(segments), encoding="utf-8")
    with _serve_record(transcript_path) as base_url:
        with pytest.raises(HTTPError) as caught:
            _request(
                f"{base_url}/api/decisions", "POST", {"segment_index": 0, "title": "下周发布"},
            )
        assert caught.value.code == 400
        assert "开始时间无效" in json.loads(caught.value.read())["error"]
        assert _request(f"{base_url}/api/decisions") == {"decisions": []}


def test_repeated_source_uses_exact_selected_character_position(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [{"start": 2.0, "end": 5.0, "text": "同意，预算同意。", "speaker": "主持人"}]
    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", "POST", {"segments": segments})
        decision = _request(
            f"{base_url}/api/decisions", "POST",
            {
                "segment_index": 0,
                "title": "确认预算",
                "source_text": "同意",
                "char_start": 5,
                "char_end": 7,
            },
        )["decision"]
        assert (decision["char_start"], decision["char_end"]) == (5, 7)
        assert decision["segment_text"][decision["char_start"]:decision["char_end"]] == "同意"

        with pytest.raises(HTTPError) as caught:
            _request(
                f"{base_url}/api/decisions", "POST",
                {"segment_index": 0, "title": "旧客户端请求", "source_text": "同意"},
            )
        assert caught.value.code == 400
        assert "重复" in json.loads(caught.value.read())["error"]
