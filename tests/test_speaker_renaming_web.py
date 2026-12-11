"""会议发言人批量改名的 HTTP 冒烟验证。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from meeting_transcript_studio.action_items import create_item, list_items
from meeting_transcript_studio.speaker_names import rename_speakers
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


def _post(url: str, payload: dict[str, object]) -> str:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request) as response:
        return response.read().decode("utf-8")


def _post_json(url: str, payload: dict[str, object]) -> dict[str, object]:
    return json.loads(_post(url, payload))


def _get_json(url: str) -> dict[str, object]:
    with urlopen(url) as response:
        return json.loads(response.read())


def test_batch_rename_updates_transcript_stats_action_items_and_srt(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    segments = [
        {"start": 0, "end": 2, "text": "我来整理会议纪要。", "speaker": "说话人 1"},
        {"start": 2, "end": 4, "text": "请周五前发送会议纪要。", "speaker": "说话人 2"},
        {"start": 4, "end": 5, "text": "我负责确认安排。", "speaker": "说话人 1"},
    ]
    transcript_path.write_text(
        json.dumps(
            {
                "segments": segments,
                "speakers": ["说话人 1", "说话人 2"],
                "speaker_colors": {"说话人 1": "#FF0000", "说话人 2": "#0000FF"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    action_items_path = tmp_path / "action_items.json"
    create_item(action_items_path, segments, 0, assignee="说话人 1")
    create_item(action_items_path, segments, 1, assignee="说话人 2")

    with _serve_record(transcript_path) as base_url:
        renamed = _post_json(
            f"{base_url}/api/speakers/rename",
            {
                "renames": [
                    {"from": "说话人 1", "to": "张三"},
                    {"from": "说话人 2", "to": "产品经理"},
                ]
            },
        )
        assert renamed["speakers"] == ["张三", "产品经理"]
        assert [segment["speaker"] for segment in renamed["segments"]] == [
            "张三", "产品经理", "张三"
        ]
        stats = {row["speaker"]: row for row in renamed["speaker_stats"]}
        assert stats["张三"]["count"] == 2
        assert stats["产品经理"]["count"] == 1
        assert [item["assignee"] for item in renamed["action_items"]] == [
            "张三", "产品经理"
        ]

        refreshed = _get_json(f"{base_url}/api/transcript")
        assert refreshed["segments"] == renamed["segments"]
        assert refreshed["speaker_stats"] == renamed["speaker_stats"]
        assert {name: color for name, color in refreshed["speaker_colors"].items()} == {
            "张三": "#FF0000", "产品经理": "#0000FF"
        }
        assert [item["speaker"] for item in list_items(action_items_path)] == [
            "张三", "产品经理"
        ]

        subtitle = _post(f"{base_url}/api/export", {"format": "srt"})
        assert "张三：我来整理会议纪要。" in subtitle
        assert "产品经理：请周五前发送会议纪要。" in subtitle

        saved_transcript = transcript_path.read_bytes()
        saved_action_items = action_items_path.read_bytes()
        for invalid_rename in (
            {"from": "张三", "to": "   "},
            {"from": 1, "to": "周宁"},
        ):
            try:
                _post_json(
                    f"{base_url}/api/speakers/rename", {"renames": [invalid_rename]}
                )
            except HTTPError as error:
                assert error.code == 400
            else:
                raise AssertionError("无效发言人姓名应返回 HTTP 400")
            assert transcript_path.read_bytes() == saved_transcript
            assert action_items_path.read_bytes() == saved_action_items


def test_core_rename_trims_names_and_preserves_original_segments() -> None:
    original = [{"speaker": " 说话人 1 ", "text": "发言"}]

    segments, speakers = rename_speakers(
        original, ["说话人 1"], {" 说话人 1 ": " 张三 "}
    )

    assert speakers == ["张三"]
    assert segments == [{"speaker": "张三", "text": "发言"}]
    assert original == [{"speaker": " 说话人 1 ", "text": "发言"}]
