"""Validate the committed action-item example through its runnable entry point."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener

from test_transcript_action_items_browser import _unused_port

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_DIR = ROOT / "examples" / "action_items"


def test_action_items_demo_loads_fixed_example_and_cleans_up(tmp_path: Path) -> None:
    expected = json.loads((EXAMPLE_DIR / "transcript.json").read_text(encoding="utf-8"))
    temporary_root = tmp_path / "temporary"
    temporary_root.mkdir()
    port = _unused_port()
    base_url = f"http://127.0.0.1:{port}"
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    log_path = tmp_path / "demo.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, str(EXAMPLE_DIR / "demo.py"), "--port", str(port)],
            cwd=ROOT,
            env={**os.environ, "TMPDIR": str(temporary_root), "PYTHONUNBUFFERED": "1"},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise AssertionError(log_path.read_text(encoding="utf-8"))
                try:
                    with opener.open(f"{base_url}/api/meetings", timeout=0.5) as response:
                        meetings = json.loads(response.read())["meetings"]
                    break
                except (OSError, URLError):
                    time.sleep(0.05)
            else:
                raise AssertionError("等待行动项样例工作台启动超时")

            assert len(meetings) == 1
            assert meetings[0]["meeting_name"] == expected["meeting_name"]
            with opener.open(f"{base_url}/api/transcript") as response:
                initial = json.loads(response.read())
            assert initial["segments"] == []
            assert initial["audio_available"] is False

            request = Request(
                f"{base_url}/api/search/all",
                data=json.dumps({"query": "预算方案"}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with opener.open(request) as response:
                results = json.loads(response.read())["results"]
            assert len(results) == 1
            assert results[0]["meeting_id"] == meetings[0]["id"]
            request = Request(
                f"{base_url}/api/meetings/select",
                data=json.dumps({"meeting_id": results[0]["meeting_id"]}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with opener.open(request) as response:
                assert json.loads(response.read())["meeting_id"] == meetings[0]["id"]

            with opener.open(f"{base_url}/api/transcript") as response:
                record = json.loads(response.read())
            assert record["meeting_name"] == expected["meeting_name"]
            assert record["segments"] == expected["segments"]
            assert record["audio_available"] is True
            with opener.open(f"{base_url}/api/audio") as response:
                assert response.read() == (ROOT / "tests" / "fixtures" / "short.wav").read_bytes()

            request = Request(
                f"{base_url}/api/action-items/suggest",
                data=b"{}",
                headers={"Content-Type": "application/json"},
            )
            with opener.open(request) as response:
                candidates = json.loads(response.read())["candidates"]
            assert [candidate["segment_index"] for candidate in candidates] == [0, 1]
            assert [candidate["assignee"] for candidate in candidates] == ["参会者甲", ""]
            assert [candidate["due_date"] for candidate in candidates] == ["2026-12-20", ""]
            for candidate, segment in zip(candidates, expected["segments"], strict=True):
                assert candidate["source_text"] == segment["text"]
                assert segment["text"][candidate["char_start"]:candidate["char_end"]] == (
                    candidate["source_text"]
                )
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)

    assert process.returncode == 0, log_path.read_text(encoding="utf-8")
    assert list(temporary_root.iterdir()) == []
