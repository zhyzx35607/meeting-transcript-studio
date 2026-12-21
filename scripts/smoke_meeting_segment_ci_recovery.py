"""通过真实 HTTP 服务验证会议片段按时间范围 TXT 导出。

运行：``uv run --locked python scripts/smoke_meeting_segment_ci_recovery.py``

脚本在临时、隔离的数据目录中预置一条会议记录，启动真实工作台子进程，
选择会议后调用正式 ``/api/export`` 接口。它不需要浏览器、录音或语音识别模型。
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from typing import BinaryIO

ROOT = Path(__file__).resolve().parents[1]
MEETING_ID = "c" * 32
MEETING_NAME = "CI 会议片段恢复冒烟"
START = 2.0
END = 5.0
SEGMENTS: list[dict[str, object]] = [
    {
        "start": 0.0,
        "end": 1.5,
        "text": "范围之前的内容。",
        "speaker": "林然",
    },
    {
        "start": 1.0,
        "end": 2.25,
        "text": "左边界相交的内容。",
        "speaker": "林然",
    },
    {
        "start": 1.5,
        "end": 2.0,
        "text": "恰好在起点结束的内容。",
        "speaker": "周宁",
    },
    {
        "start": 2.0,
        "end": 2.75,
        "text": "从起点开始的内容。",
        "speaker": "周宁",
    },
    {
        "start": 2.75,
        "end": 3.5,
        "text": "完全包含的内容。",
        "speaker": "  ",
    },
    {
        "start": 4.0,
        "end": 5.0,
        "text": "在终点结束的内容。",
    },
    {
        "start": 4.5,
        "end": 6.0,
        "text": "右边界相交的内容。",
        "speaker": "林然",
    },
    {
        "start": 5.0,
        "end": 5.5,
        "text": "恰好从终点开始的内容。",
        "speaker": "周宁",
    },
    {
        "start": 6.5,
        "end": 7.0,
        "text": "范围之后的内容。",
        "speaker": "周宁",
    },
]
EXPECTED_TXT = (
    "[00:00:01:000–00:00:02:250] 林然：左边界相交的内容。\n"
    "[00:00:01:500–00:00:02:000] 周宁：恰好在起点结束的内容。\n"
    "[00:00:02:000–00:00:02:750] 周宁：从起点开始的内容。\n"
    "[00:00:02:750–00:00:03:500] 未标注：完全包含的内容。\n"
    "[00:00:04:000–00:00:05:000] 未标注：在终点结束的内容。\n"
    "[00:00:04:500–00:00:06:000] 林然：右边界相交的内容。\n"
    "[00:00:05:000–00:00:05:500] 周宁：恰好从终点开始的内容。\n"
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


def service_log(log_path: Path) -> str:
    return log_path.read_text(encoding="utf-8", errors="replace")


def stop_app(process: subprocess.Popen[bytes], log_file: BinaryIO) -> None:
    try:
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
            raise RuntimeError(
                "网页服务启动失败，服务日志：\n" + service_log(log_path)
            )
        try:
            with urllib.request.urlopen(f"{base_url}/", timeout=1) as response:
                if response.status >= 400:
                    raise RuntimeError(
                        f"网页服务返回 HTTP {response.status}，服务日志：\n"
                        + service_log(log_path)
                    )
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时，服务日志：\n" + service_log(log_path))


def exchange_json(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    path: str,
    payload: dict[str, object],
    status_log: list[str],
) -> tuple[int, object, bytes]:
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        response = opener.open(request, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        body = response.read()
        status_log.append(f"POST {path} -> HTTP {response.status}")
        return response.status, response.headers, body


def post_json(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    path: str,
    payload: dict[str, object],
    status_log: list[str],
) -> object:
    status, _, body = exchange_json(opener, base_url, path, payload, status_log)
    assert status == 200, (
        f"{path} 返回 HTTP {status}：{body.decode('utf-8', errors='replace')}"
    )
    return json.loads(body)


def write_record(transcript_path: Path) -> dict[str, object]:
    record: dict[str, object] = {
        "segments": copy.deepcopy(SEGMENTS),
        "speakers": ["林然", "周宁"],
        "meeting_name": MEETING_NAME,
        "meeting_date": "2026-12-18",
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "minutes_summary": "",
    }
    transcript_path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return record


def download_time_range_txt(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    download_path: Path,
    status_log: list[str],
) -> str:
    status, headers, body = exchange_json(
        opener,
        base_url,
        "/api/export",
        {"format": "txt", "start": START, "end": END},
        status_log,
    )
    status_log.append(f"Content-Type: {headers.get('Content-Type')}")
    status_log.append(f"Content-Disposition: {headers.get('Content-Disposition')}")
    assert status == 200, f"TXT 导出返回 HTTP {status}：{body!r}"
    assert headers.get("Content-Type") == "text/plain; charset=utf-8"
    assert headers.get("Content-Disposition") == (
        'attachment; filename="transcript.txt"'
    )
    download_path.write_bytes(body)
    return download_path.read_text(encoding="utf-8")


def run(artifacts_dir: Path | None = None) -> None:
    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser()
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="meeting-segment-ci-recovery-smoke-", dir=temporary_root
    ) as temporary:
        temporary_path = Path(temporary)
        data_dir = temporary_path / "meeting-data"
        meeting_dir = data_dir / "meetings" / MEETING_ID
        meeting_dir.mkdir(parents=True)
        transcript_path = meeting_dir / "transcript.json"
        original_record = write_record(transcript_path)

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["TMPDIR"] = str(temporary_root)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temporary_path / "server.log"
        download_path = temporary_path / "transcript.txt"
        process: subprocess.Popen[bytes] | None = None
        log_file: BinaryIO | None = None
        status_log: list[str] = []
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar())
        )
        try:
            process, log_file = start_app(port, environment, log_path)
            wait_for_server(process, base_url, log_path)

            post_json(
                opener,
                base_url,
                "/api/meetings/select",
                {"meeting_id": MEETING_ID},
                status_log,
            )
            actual_content = download_time_range_txt(
                opener, base_url, download_path, status_log
            )
            assert actual_content == EXPECTED_TXT, (
                "时间范围 TXT 正文不符，未保留闭区间边界、原始时间戳、正文、发言人或顺序：\n"
                + actual_content
            )

            persisted_record = json.loads(transcript_path.read_text(encoding="utf-8"))
            assert persisted_record == original_record, "导出不应修改原始会议记录"
            print("\n".join(status_log))
            print("[通过] 真实会议上下文、闭区间时间筛选和 TXT 下载正文均正确")
        except Exception as error:
            diagnostics = service_log(log_path) if log_path.exists() else "（服务日志不存在）"
            raise RuntimeError(
                f"会议片段恢复冒烟失败：{error}\nHTTP 状态：{status_log}\n服务日志：\n{diagnostics}"
            ) from error
        finally:
            if process is not None and log_file is not None:
                stop_app(process, log_file)
            if log_path.exists() and "Traceback" in service_log(log_path):
                raise RuntimeError("网页服务日志包含 Traceback：\n" + service_log(log_path))
        if artifacts_dir is not None:
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            (artifacts_dir / "transcript.txt").write_bytes(download_path.read_bytes())
            (artifacts_dir / "source-transcript.json").write_bytes(transcript_path.read_bytes())
            (artifacts_dir / "http-status.log").write_text(
                "\n".join(status_log) + "\n", encoding="utf-8"
            )
            (artifacts_dir / "server.log").write_bytes(log_path.read_bytes())
    print("[通过] 服务进程已退出，临时会议和下载文件已清理")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="启动真实服务并验证既有会议片段 TXT 导出")
    parser.add_argument(
        "--artifacts-dir", type=Path, help="可选：另存已校验的真实下载文件和合成源记录"
    )
    run(parser.parse_args().artifacts_dir)
