"""发言人合并预览、确认与跨记录同步的 HTTP 验证。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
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
    url: str,
    payload: dict[str, object] | None = None,
    *,
    method: str | None = None,
) -> tuple[dict[str, object] | None, bytes]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None,
        headers={"Content-Type": "application/json"},
        method=method or ("POST" if payload is not None else "GET"),
    )
    with urlopen(request) as response:
        raw = response.read()
        if "json" in response.headers.get("Content-Type", ""):
            return json.loads(raw), raw
        return None, raw


def _json(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    result, _ = _request(url, payload)
    assert result is not None
    return result


def _segments() -> list[dict[str, object]]:
    return [
        {"start": 0.0, "end": 1.25, "text": "源发言的原文片段。", "speaker": "发言人甲"},
        {"start": 1.25, "end": 3.0, "text": "目标发言原文。", "speaker": "发言人乙"},
        {"start": 3.0, "end": 4.5, "text": "源发言继续。", "speaker": "发言人甲"},
        {"start": 4.5, "end": 5.0, "text": "旁听者补充。", "speaker": "发言人丙"},
    ]


def _write_record(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "segments": _segments(),
                "speakers": ["发言人甲", "发言人乙", "发言人丙"],
                "speaker_colors": {
                    "发言人甲": "#FF0000",
                    "发言人乙": "#0000FF",
                    "发言人丙": "#00FF00",
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path.read_bytes()


def test_merge_preview_is_read_only_when_cancelled(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    saved_transcript = _write_record(transcript_path)
    action_items_path = transcript_path.with_name("action_items.json")
    decisions_path = transcript_path.with_name("decisions.json")

    with _serve_record(transcript_path) as base_url:
        preview = _json(
            f"{base_url}/api/speakers/merge/preview",
            {"source": "发言人甲", "target": "发言人乙"},
        )
        assert isinstance(preview.get("preview_token"), str)
        assert preview["preview_token"]
        assert transcript_path.read_bytes() == saved_transcript
        assert not action_items_path.exists()
        assert not decisions_path.exists()

    # Closing the preview without confirming is the cancel operation.
    assert transcript_path.read_bytes() == saved_transcript
    assert not action_items_path.exists()
    assert not decisions_path.exists()


def test_merge_rejects_stale_preview_without_writing(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    _write_record(transcript_path)
    action_items_path = transcript_path.with_name("action_items.json")
    decisions_path = transcript_path.with_name("decisions.json")

    with _serve_record(transcript_path) as base_url:
        preview = _json(
            f"{base_url}/api/speakers/merge/preview",
            {"source": "发言人甲", "target": "发言人乙"},
        )
        changed_segments = _segments()
        changed_segments[0] = {**changed_segments[0], "text": "已被修改的源发言。"}
        _json(
            f"{base_url}/api/transcript/save",
            {
                "segments": changed_segments,
                "speakers": ["发言人甲", "发言人乙", "发言人丙"],
                "speaker_colors": {
                    "发言人甲": "#FF0000",
                    "发言人乙": "#0000FF",
                    "发言人丙": "#00FF00",
                },
            },
        )
        before_rejected_confirmation = {
            path: path.read_bytes() if path.exists() else None
            for path in (transcript_path, action_items_path, decisions_path)
        }

        with pytest.raises(HTTPError) as error:
            _json(
                f"{base_url}/api/speakers/merge",
                {
                    "source": "发言人甲",
                    "target": "发言人乙",
                    "preview_token": preview["preview_token"],
                },
            )
        assert error.value.code == 409
        assert {
            path: path.read_bytes() if path.exists() else None
            for path in (transcript_path, action_items_path, decisions_path)
        } == before_rejected_confirmation


def test_merge_preview_token_cannot_be_reused_with_another_target(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    saved_transcript = _write_record(transcript_path)
    action_items_path = transcript_path.with_name("action_items.json")
    decisions_path = transcript_path.with_name("decisions.json")

    with _serve_record(transcript_path) as base_url:
        preview = _json(
            f"{base_url}/api/speakers/merge/preview",
            {"source": "发言人甲", "target": "发言人乙"},
        )

        with pytest.raises(HTTPError) as error:
            _json(
                f"{base_url}/api/speakers/merge",
                {
                    "source": "发言人甲",
                    "target": "发言人丙",
                    "preview_token": preview["preview_token"],
                },
            )
        assert error.value.code == 409
        assert transcript_path.read_bytes() == saved_transcript
        assert not action_items_path.exists()
        assert not decisions_path.exists()


def test_merge_keeps_replacement_undo_snapshot_aligned(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = _segments()
    _write_record(transcript_path)

    with _serve_record(transcript_path) as base_url:
        replacement_preview = _json(
            f"{base_url}/api/replace/preview",
            {"find": "源发言的原文", "replacement": "源发言的校正文"},
        )
        applied = _json(
            f"{base_url}/api/replace/apply",
            {
                "find": "源发言的原文",
                "replacement": "源发言的校正文",
                "selected": [replacement_preview["matches"][0]["id"]],
            },
        )
        assert applied["segments"][0]["text"] == "源发言的校正文片段。"

        merge_preview = _json(
            f"{base_url}/api/speakers/merge/preview",
            {"source": "发言人甲", "target": "发言人乙"},
        )
        _json(
            f"{base_url}/api/speakers/merge",
            {
                "source": "发言人甲",
                "target": "发言人乙",
                "preview_token": merge_preview["preview_token"],
            },
        )

        undone = _json(f"{base_url}/api/undo", {})
        expected = [
            {**segment, "speaker": "发言人乙"}
            if segment["speaker"] == "发言人甲"
            else segment
            for segment in original
        ]
        assert undone["undone"] is True
        assert undone["segments"] == expected


def test_confirmed_merge_syncs_references_stats_exports_and_persists(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    _write_record(transcript_path)
    action_items_path = transcript_path.with_name("action_items.json")
    decisions_path = transcript_path.with_name("decisions.json")

    with _serve_record(transcript_path) as base_url:
        created_item = _json(
            f"{base_url}/api/action-items",
            {
                "segment_index": 0,
                "text": "跟进源发言事项。",
                "source_text": "源发言的原文片段。",
                "assignee": "发言人甲",
            },
        )["item"]
        created_decision = _json(
            f"{base_url}/api/decisions",
            {
                "segment_index": 0,
                "title": "保留源发言中的决定",
                "source_text": "源发言的原文片段。",
            },
        )["decision"]
        before_preview = {
            path: path.read_bytes()
            for path in (transcript_path, action_items_path, decisions_path)
        }

        preview = _json(
            f"{base_url}/api/speakers/merge/preview",
            {"source": "发言人甲", "target": "发言人乙"},
        )
        assert {
            path: path.read_bytes()
            for path in (transcript_path, action_items_path, decisions_path)
        } == before_preview
        _json(
            f"{base_url}/api/speakers/merge",
            {
                "source": "发言人甲",
                "target": "发言人乙",
                "preview_token": preview["preview_token"],
            },
        )

        merged = _json(f"{base_url}/api/transcript")
        assert merged["speakers"] == ["发言人乙", "发言人丙"]
        assert merged["segments"] == [
            {**segment, "speaker": "发言人乙"}
            if segment["speaker"] == "发言人甲"
            else segment
            for segment in _segments()
        ]
        assert merged["speaker_colors"] == {
            "发言人乙": "#0000FF",
            "发言人丙": "#00FF00",
        }
        stats = {row["speaker"]: row for row in merged["speaker_stats"]}
        assert stats["发言人乙"]["count"] == 3
        assert stats["发言人乙"]["duration_seconds"] == 4.5
        assert "发言人甲" not in stats

        filtered = _json(
            f"{base_url}/api/transcript?{urlencode({'speaker': '发言人乙'})}"
        )
        assert [segment["text"] for segment in filtered["segments"]] == [
            "源发言的原文片段。",
            "目标发言原文。",
            "源发言继续。",
        ]
        filtered_stats = {row["speaker"]: row for row in filtered["speaker_stats"]}
        assert filtered_stats["发言人乙"]["count"] == 3

        item = _json(f"{base_url}/api/action-items?status=all")["items"][0]
        assert item["id"] == created_item["id"]
        assert item["speaker"] == "发言人乙"
        assert item["assignee"] == "发言人乙"
        assert item["source_text"] == created_item["source_text"]
        decision = _json(f"{base_url}/api/decisions")["decisions"][0]
        assert decision["id"] == created_decision["id"]
        assert decision["speaker"] == "发言人乙"
        assert decision["source_text"] == created_decision["source_text"]
        assert (decision["start"], decision["end"]) == (
            created_decision["start"],
            created_decision["end"],
        )

        _, subtitle_bytes = _request(f"{base_url}/api/export", {"format": "srt"})
        subtitle = subtitle_bytes.decode("utf-8")
        assert "发言人乙：源发言的原文片段。" in subtitle
        assert "发言人乙：目标发言原文。" in subtitle
        assert "发言人乙：源发言继续。" in subtitle

    with _serve_record(transcript_path) as base_url:
        restored = _json(f"{base_url}/api/transcript")
        assert restored["speakers"] == ["发言人乙", "发言人丙"]
        assert restored["speaker_colors"] == {
            "发言人乙": "#0000FF",
            "发言人丙": "#00FF00",
        }
        assert [segment["speaker"] for segment in restored["segments"]] == [
            "发言人乙", "发言人乙", "发言人乙", "发言人丙"
        ]
        assert _json(f"{base_url}/api/action-items?status=all")["items"][0][
            "assignee"
        ] == "发言人乙"
        assert _json(f"{base_url}/api/decisions")["decisions"][0][
            "speaker"
        ] == "发言人乙"
