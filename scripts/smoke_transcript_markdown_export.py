"""用临时转写和真实 HTTP 服务验证完整转录 Markdown 下载。

运行：uv run --locked python scripts/smoke_transcript_markdown_export.py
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
SEGMENTS = [
    {
        "start": 1,
        "end": 4.25,
        "text": "会议先讨论上线计划。",
        "speaker": "林然",
    },
    {
        "start": 9,
        "end": 12.5,
        "text": "随后确认由周宁跟进。",
        "speaker": "周宁",
    },
]
EXPECTED_MARKDOWN = (
    "# Markdown 导出冒烟会议\n\n"
    "**00:00:01:000–00:00:04:250** 林然：会议先讨论上线计划。\n\n"
    "**00:00:09:000–00:00:12:500** 周宁：随后确认由周宁跟进。\n"
)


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


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="transcript-markdown-export-smoke-") as temporary:
        temporary_path = Path(temporary)
        data_dir = temporary_path / "meeting-data"
        data_dir.mkdir()
        (data_dir / "transcript.json").write_text(
            json.dumps(
                {"meeting_name": "Markdown 导出冒烟会议", "segments": SEGMENTS},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        process: subprocess.Popen[bytes] | None = None
        log_file: BinaryIO | None = None
        try:
            process, log_file = start_app(
                port,
                environment,
                temporary_path / "server.log",
            )
            wait_for_server(process, base_url, temporary_path / "server.log")

            with urllib.request.urlopen(f"{base_url}/", timeout=10) as response:
                page = response.read().decode("utf-8")
                assert response.status == 200
            assert "听记 · 本地会议转写" in page
            assert "会议记录" in page
            assert 'id="export-markdown"' in page
            assert "下载 Markdown" in page
            print("[PASS] 真实 HTTP GET / 返回会议工作台页面")
            print("[PASS] 会议工作台显示 Markdown 下载入口")

            request = urllib.request.Request(
                f"{base_url}/api/export",
                data=json.dumps({"format": "markdown"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                markdown_bytes = response.read()
                headers = response.headers
                assert response.status == 200

            export_path = temporary_path / "exports" / "transcript.md"
            export_path.parent.mkdir(parents=True)
            export_path.write_bytes(markdown_bytes)
            markdown = export_path.read_text(encoding="utf-8")
            assert markdown == EXPECTED_MARKDOWN, f"导出 Markdown 内容不符合预期：\n{markdown}"
            assert headers.get("Content-Type") == "text/markdown; charset=utf-8"
            assert headers.get("Content-Disposition") == 'attachment; filename="transcript.md"'
            print("[PASS] Markdown 文件保留标题、时间戳、发言人、正文和原始顺序")
            print("[PASS] 下载响应头和 transcript.md 文件名正确")
        finally:
            if process is not None and log_file is not None:
                stop_app(process, log_file)


if __name__ == "__main__":
    run()
