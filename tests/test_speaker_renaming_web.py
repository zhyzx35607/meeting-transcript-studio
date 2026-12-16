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


def test_batch_rename_updates_transcript_only_and_preserves_srt_content(tmp_path: Path) -> None:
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
    original_action_items = list_items(action_items_path)

    with _serve_record(transcript_path) as base_url:
        original_decision = _post_json(
            f"{base_url}/api/decisions",
            {
                "segment_index": 0,
                "title": "整理会议纪要",
                "source_text": "我来整理会议纪要。",
            },
        )["decision"]
        decisions_path = tmp_path / "decisions.json"
        original_decisions = _get_json(f"{base_url}/api/decisions")["decisions"]
        original_action_items_bytes = action_items_path.read_bytes()
        original_decisions_bytes = decisions_path.read_bytes()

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
        expected_segments = [
            {**segments[0], "speaker": "张三"},
            {**segments[1], "speaker": "产品经理"},
            {**segments[2], "speaker": "张三"},
        ]
        assert renamed["segments"] == expected_segments
        stats = {row["speaker"]: row for row in renamed["speaker_stats"]}
        assert stats["张三"]["count"] == 2
        assert stats["产品经理"]["count"] == 1
        assert sum(row["count"] for row in stats.values()) == len(segments)

        refreshed = _get_json(f"{base_url}/api/transcript")
        assert refreshed["segments"] == expected_segments
        assert refreshed["speakers"] == ["张三", "产品经理"]
        assert refreshed["speaker_stats"] == renamed["speaker_stats"]
        assert {name: color for name, color in refreshed["speaker_colors"].items()} == {
            "张三": "#FF0000", "产品经理": "#0000FF"
        }
        assert list_items(action_items_path) == original_action_items
        assert _get_json(f"{base_url}/api/decisions")["decisions"] == original_decisions
        assert original_decisions == [original_decision]
        assert action_items_path.read_bytes() == original_action_items_bytes
        assert decisions_path.read_bytes() == original_decisions_bytes
        saved_transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
        assert saved_transcript["segments"] == expected_segments
        assert saved_transcript["speakers"] == ["张三", "产品经理"]
        assert saved_transcript["speaker_colors"] == {
            "张三": "#FF0000", "产品经理": "#0000FF"
        }

        subtitle = _post(f"{base_url}/api/export", {"format": "srt"})
        assert subtitle == (
            "1\n00:00:00,000 --> 00:00:02,000\n张三：我来整理会议纪要。\n\n"
            "2\n00:00:02,000 --> 00:00:04,000\n产品经理：请周五前发送会议纪要。\n\n"
            "3\n00:00:04,000 --> 00:00:05,000\n张三：我负责确认安排。\n"
        )

        saved_transcript = transcript_path.read_bytes()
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
            assert action_items_path.read_bytes() == original_action_items_bytes
            assert decisions_path.read_bytes() == original_decisions_bytes


def test_batch_rename_is_isolated_to_one_meeting(tmp_path: Path) -> None:
    segments = [
        {"start": 0, "end": 2, "text": "我来整理会议纪要。", "speaker": "说话人 1"},
    ]
    first_path = tmp_path / "meeting-one" / "transcript.json"
    second_path = tmp_path / "meeting-two" / "transcript.json"
    for transcript_path in (first_path, second_path):
        transcript_path.parent.mkdir()
        transcript_path.write_text(
            json.dumps(
                {
                    "segments": segments,
                    "speakers": ["说话人 1"],
                    "speaker_colors": {"说话人 1": "#FF0000"},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        create_item(
            transcript_path.with_name("action_items.json"),
            segments,
            0,
            assignee="说话人 1",
        )

    with _serve_record(first_path) as first_url, _serve_record(second_path) as second_url:
        for base_url in (first_url, second_url):
            _post_json(
                f"{base_url}/api/decisions",
                {
                    "segment_index": 0,
                    "title": "整理会议纪要",
                    "source_text": "我来整理会议纪要。",
                },
            )

        second_transcript_before = _get_json(f"{second_url}/api/transcript")
        second_action_items_before = list_items(
            second_path.with_name("action_items.json")
        )
        second_decisions_before = _get_json(f"{second_url}/api/decisions")["decisions"]

        _post_json(
            f"{first_url}/api/speakers/rename",
            {"renames": [{"from": "说话人 1", "to": "张三"}]},
        )

        second_transcript_after = _get_json(f"{second_url}/api/transcript")
        assert second_transcript_after["segments"] == second_transcript_before["segments"]
        assert second_transcript_after["speakers"] == second_transcript_before["speakers"]
        assert second_transcript_after["speaker_colors"] == second_transcript_before["speaker_colors"]
        assert list_items(second_path.with_name("action_items.json")) == second_action_items_before
        assert _get_json(f"{second_url}/api/decisions")["decisions"] == second_decisions_before


def test_core_rename_trims_names_and_preserves_original_segments() -> None:
    original = [{"speaker": " 说话人 1 ", "text": "发言"}]

    segments, speakers = rename_speakers(
        original, ["说话人 1"], {" 说话人 1 ": " 张三 "}
    )

    assert speakers == ["张三"]
    assert segments == [{"speaker": "张三", "text": "发言"}]
    assert original == [{"speaker": " 说话人 1 ", "text": "发言"}]
