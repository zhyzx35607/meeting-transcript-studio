"""通过真实 HTTP 服务验证已保存会议记录的 SRT 下载及空转录稿处理。

运行：python scripts/smoke_transcript_srt_export.py
脚本使用临时本地转录数据，不需要浏览器、音频或语音识别模型。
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
        "start": 1.25,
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
EXPECTED_SRT = (
    "1\n"
    "00:00:01,250 --> 00:00:04,250\n"
    "林然：会议先讨论上线计划。\n"
    "\n"
    "2\n"
    "00:00:09,000 --> 00:00:12,500\n"
    "周宁：随后确认由周宁跟进。\n"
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


def post_json(base_url: str, path: str, payload: dict[str, object]) -> bytes:
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        assert response.status == 200, f"{path} 返回 HTTP {response.status}"
        return response.read()


def download_srt(base_url: str) -> bytes:
    request = urllib.request.Request(
        f"{base_url}/api/export",
        data=json.dumps({"format": "srt"}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        assert response.status == 200, f"SRT 导出返回 HTTP {response.status}"
        assert response.headers.get("Content-Type") == "application/x-subrip; charset=utf-8"
        assert response.headers.get("Content-Disposition") == (
            'attachment; filename="transcript.srt"'
        )
        return response.read()


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="transcript-srt-export-smoke-") as temporary:
        temporary_path = Path(temporary)
        data_dir = temporary_path / "meeting-data"
        data_dir.mkdir()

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

            with urllib.request.urlopen(f"{base_url}/", timeout=10) as response:
                page = response.read().decode("utf-8")
                assert response.status == 200
            assert 'id="export-format"' in page
            assert '<option value="srt">字幕 SRT</option>' in page
            assert 'class="button button-outline export-button"' in page
            print("[PASS] 真实 HTTP 网页包含 SRT 格式选择及导出入口")

            post_json(base_url, "/api/transcript/save", {"segments": SEGMENTS})
            with urllib.request.urlopen(f"{base_url}/api/transcript", timeout=10) as response:
                transcript = json.loads(response.read())
                assert response.status == 200
            assert transcript["segments"] == SEGMENTS, "示例转录未通过真实 HTTP 保存"

            exported_srt = download_srt(base_url)
            export_path = temporary_path / "transcript.srt"
            export_path.write_bytes(exported_srt)
            actual_srt = export_path.read_text(encoding="utf-8")
            assert actual_srt == EXPECTED_SRT, (
                f"SRT 正文、时间戳、序号或发言人不符：\n{actual_srt}"
            )
            print("[PASS] 多段 SRT 下载保留正文、发言人、毫秒时间戳及原始顺序")
            print("[PASS] SRT 响应为 transcript.srt 附件")

            post_json(base_url, "/api/transcript/save", {"segments": []})
            with urllib.request.urlopen(f"{base_url}/api/transcript", timeout=10) as response:
                transcript = json.loads(response.read())
                assert response.status == 200
            assert transcript["segments"] == [], "空记录未通过真实 HTTP 保存"
            print("[PASS] 空转录稿可保存并正确返回无片段状态")
        finally:
            if process is not None and log_file is not None:
                stop_app(process, log_file)


if __name__ == "__main__":
    run()
