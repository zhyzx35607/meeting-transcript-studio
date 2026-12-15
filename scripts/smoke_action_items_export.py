"""用脱敏转写和真实 HTTP API 验证行动项 Markdown 导出。

运行：python scripts/smoke_action_items_export.py
脚本只启动回环 HTTP 服务，不需要浏览器、音频或语音识别模型。
"""

from __future__ import annotations

import importlib
import json
import sys
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TranscriptRequestHandler = importlib.import_module(
    "meeting_transcript_studio.web"
).TranscriptRequestHandler


SEGMENTS = [
    {
        "start": 37.5,
        "end": 42.0,
        "text": "王敏负责在2026年12月20日前提交预算方案。",
        "speaker": "主持人",
    }
]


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
) -> tuple[dict[str, object] | None, bytes, dict[str, str]]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method=method or ("POST" if payload is not None else "GET"),
    )
    with urlopen(request, timeout=10) as response:
        raw = response.read()
        content_type = response.headers.get("Content-Type", "")
        headers = dict(response.headers.items())
    if "json" in content_type:
        return json.loads(raw), raw, headers
    return None, raw, headers


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="action-items-export-smoke-") as temporary:
        transcript_path = Path(temporary) / "data" / "transcript.json"
        with _serve_record(transcript_path) as base_url:
            _request(f"{base_url}/api/transcript/save", {"segments": SEGMENTS})

            suggested, _, _ = _request(f"{base_url}/api/action-items/suggest", {})
            assert suggested is not None
            candidates = suggested["candidates"]
            assert candidates == [
                {
                    "segment_index": 0,
                    "text": SEGMENTS[0]["text"],
                    "source_text": SEGMENTS[0]["text"],
                    "char_start": 0,
                    "char_end": len(SEGMENTS[0]["text"]),
                    "assignee": "王敏",
                    "due_date": "2026-12-20",
                }
            ], f"候选内容与负责人/截止日期不符：{candidates}"
            print("[PASS] 保存转写并识别行动项候选、负责人和截止日期")

            candidate = candidates[0]
            created, _, _ = _request(
                f"{base_url}/api/action-items",
                {
                    "segment_index": candidate["segment_index"],
                    "text": "提交预算方案",
                    "source_text": candidate["source_text"],
                    "char_start": candidate["char_start"],
                    "char_end": candidate["char_end"],
                    "assignee": candidate["assignee"],
                    "due_date": candidate["due_date"],
                },
            )
            assert created is not None and isinstance(created.get("item"), dict)
            item_id = created["item"]["id"]
            assert isinstance(item_id, str) and item_id

            edited, _, _ = _request(
                f"{base_url}/api/action-items/{item_id}",
                {"assignee": "李华", "due_date": "2026-12-22"},
                method="PATCH",
            )
            assert edited is not None and isinstance(edited.get("item"), dict)
            item = edited["item"]
            assert item["assignee"] == "李华"
            assert item["due_date"] == "2026-12-22"
            assert item["source_text"] == SEGMENTS[0]["text"]
            assert item["speaker"] == SEGMENTS[0]["speaker"]
            assert (item["start"], item["end"]) == (37.5, 42.0)

            listed, _, _ = _request(f"{base_url}/api/action-items?status=all")
            assert listed is not None
            assert listed["items"] == [item]
            print("[PASS] 创建并编辑行动项，保留来源原文、发言人与时间锚点")

            _, markdown_bytes, headers = _request(
                f"{base_url}/api/action-items/export?format=markdown"
            )
            markdown = markdown_bytes.decode("utf-8")
            export_path = Path(temporary) / "exports" / "meeting-action-items.md"
            export_path.parent.mkdir(parents=True)
            export_path.write_text(markdown, encoding="utf-8")
            markdown = export_path.read_text(encoding="utf-8")
            assert "- [ ] 提交预算方案" in markdown
            assert "负责人：李华；截止日期：2026-12-22" in markdown
            assert "原文：主持人 00:00:38–00:00:42" in markdown
            assert SEGMENTS[0]["text"] in markdown
            assert headers.get("Content-Type", "").startswith("text/markdown")
            disposition = headers.get("Content-Disposition", "")
            assert 'filename="meeting-action-items.md"' in disposition
            assert "filename*=UTF-8''" in disposition
            print(f"[PASS] Markdown 导出文件包含编辑结果、原文和时间戳：{export_path.name}")


if __name__ == "__main__":
    run()
