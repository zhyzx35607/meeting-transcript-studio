"""用临时转写和真实 HTTP 服务验证行动项建议、创建及 Markdown 导出。

运行：uv run --locked python scripts/smoke_transcript_action_list.py
脚本不需要浏览器、音频或语音识别模型。
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import BinaryIO

ROOT = Path(__file__).resolve().parents[1]
MEETING_NAME = "行动项清单冒烟会议"
ACTION_TEXT = "王敏负责在2026年12月20日前提交预算方案。"
SEGMENTS = [
    {
        "start": 37.0,
        "end": 42.0,
        "text": ACTION_TEXT,
        "speaker": "主持人",
    }
]


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(
    port: int,
    environment: dict[str, str],
    log_path: Path,
) -> tuple[subprocess.Popen[bytes], BinaryIO]:
    command = [
        sys.executable,
        "-B",
        "-m",
        "meeting_transcript_studio.cli",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    log_file = log_path.open("ab")
    try:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=environment,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    except Exception:
        log_file.close()
        raise
    return process, log_file


def stop_app(process: subprocess.Popen[bytes], log_file: BinaryIO) -> None:
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    finally:
        log_file.close()


def wait_for_server(
    process: subprocess.Popen[bytes], base_url: str, log_path: Path
) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"网页服务意外退出，服务日志：\n{log}")
        try:
            with urllib.request.urlopen(f"{base_url}/", timeout=1):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时。")


def request_json(
    url: str,
    payload: dict[str, object] | None = None,
    *,
    method: str | None = None,
) -> dict[str, object]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method=method or ("POST" if payload is not None else "GET"),
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="transcript-action-list-smoke-") as temporary:
        temporary_path = Path(temporary)
        data_dir = temporary_path / "meeting-data"
        data_dir.mkdir()
        (data_dir / "transcript.json").write_text(
            json.dumps(
                {"meeting_name": MEETING_NAME, "segments": SEGMENTS},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temporary_path / "server.log"
        process: subprocess.Popen[bytes] | None = None
        log_file: BinaryIO | None = None
        try:
            process, log_file = start_app(port, environment, log_path)
            wait_for_server(process, base_url, log_path)

            suggested = request_json(f"{base_url}/api/action-items/suggest", {})
            candidates = suggested.get("candidates")
            assert isinstance(candidates, list) and len(candidates) == 1, (
                f"应识别一个行动项候选，实际为：{candidates}"
            )
            candidate = candidates[0]
            assert candidate == {
                "segment_index": 0,
                "text": ACTION_TEXT,
                "source_text": ACTION_TEXT,
                "char_start": 0,
                "char_end": len(ACTION_TEXT),
                "assignee": "王敏",
                "due_date": "2026-12-20",
            }, f"行动项候选内容不符合预期：{candidate}"
            print("[PASS] 真实 HTTP 服务从转写中建议行动项、负责人和截止日期")

            created = request_json(
                f"{base_url}/api/action-items",
                {
                    "segment_index": candidate["segment_index"],
                    "text": candidate["text"],
                    "source_text": candidate["source_text"],
                    "char_start": candidate["char_start"],
                    "char_end": candidate["char_end"],
                    "assignee": candidate["assignee"],
                    "due_date": candidate["due_date"],
                },
            )
            item = created.get("item")
            assert isinstance(item, dict), f"创建行动项失败：{created}"
            assert item["text"] == ACTION_TEXT
            assert item["assignee"] == "王敏"
            assert item["due_date"] == "2026-12-20"
            assert item["source_text"] == ACTION_TEXT
            assert item["speaker"] == "主持人"
            assert (item["start"], item["end"]) == (37.0, 42.0)
            print("[PASS] 从建议创建行动项并保留原文、发言人与时间锚点")

            export_request = urllib.request.Request(
                f"{base_url}/api/action-items/export?format=markdown",
                method="GET",
            )
            with urllib.request.urlopen(export_request, timeout=10) as response:
                markdown_bytes = response.read()
                headers = response.headers
                assert response.status == 200

            export_path = temporary_path / "会议行动清单.md"
            export_path.write_bytes(markdown_bytes)
            markdown = export_path.read_text(encoding="utf-8")
            assert f"- [ ] {ACTION_TEXT}" in markdown
            assert "负责人：王敏；截止日期：2026-12-20" in markdown
            assert "原文：主持人 00:00:37–00:00:42" in markdown
            assert f"转写片段 1：{ACTION_TEXT}" in markdown
            assert headers.get("Content-Type", "").startswith("text/markdown")
            disposition = headers.get("Content-Disposition", "")
            assert 'filename="meeting-action-items.md"' in disposition
            print("[PASS] Markdown 下载文件包含行动项、负责人、截止日期、原文和时间戳")
        finally:
            if process is not None and log_file is not None:
                stop_app(process, log_file)


if __name__ == "__main__":
    run()
