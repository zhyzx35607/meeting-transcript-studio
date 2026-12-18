"""通过真实网页和 API 验证字幕下载及无效记录处理。

运行：uv run --locked python scripts/smoke_transcript_subtitle_export.py
脚本使用 $TMPDIR 下的本地会议数据，不需要浏览器、音频或语音识别模型。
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
from http.cookiejar import CookieJar
from pathlib import Path
from typing import BinaryIO

ROOT = Path(__file__).resolve().parents[1]
MEETING_ID = "a" * 32
MEETING_NAME = "字幕导出冒烟会议"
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
EXPECTED_VTT = (
    "WEBVTT\n"
    "\n"
    "00:00:01.250 --> 00:00:04.250\n"
    "林然：会议先讨论上线计划。\n"
    "\n"
    "00:00:09.000 --> 00:00:12.500\n"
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


def exchange_json(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    path: str,
    payload: dict[str, object],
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
        return response.status, response.headers, response.read()


def post_json(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    path: str,
    payload: dict[str, object],
) -> object:
    status, _, body = exchange_json(opener, base_url, path, payload)
    assert status == 200, f"{path} 返回 HTTP {status}：{body.decode('utf-8', errors='replace')}"
    return json.loads(body)


def write_record(transcript_path: Path, segments: list[dict[str, object]]) -> None:
    record = {
        "segments": segments,
        "speakers": ["林然", "周宁"],
        "meeting_name": MEETING_NAME,
        "meeting_date": "2026-12-18",
    }
    transcript_path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def download_subtitle(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    temporary_path: Path,
    format_name: str,
    expected_content: str,
) -> None:
    status, headers, body = exchange_json(
        opener,
        base_url,
        "/api/export",
        {"format": format_name},
    )
    assert status == 200, f"{format_name.upper()} 导出返回 HTTP {status}：{body!r}"
    expected_content_type = (
        "application/x-subrip; charset=utf-8"
        if format_name == "srt"
        else "text/vtt; charset=utf-8"
    )
    assert headers.get("Content-Type") == expected_content_type
    assert headers.get("Content-Disposition") == (
        f'attachment; filename="transcript.{format_name}"'
    )

    download_path = temporary_path / f"transcript.{format_name}"
    download_path.write_bytes(body)
    actual_content = download_path.read_text(encoding="utf-8")
    assert actual_content == expected_content, (
        f"{format_name.upper()} 正文、发言人、时间轴或顺序不符：\n{actual_content}"
    )


def verify_invalid_export(
    opener: urllib.request.OpenerDirector,
    base_url: str,
    format_name: str,
    label: str,
) -> None:
    status, headers, body = exchange_json(
        opener,
        base_url,
        "/api/export",
        {"format": format_name},
    )
    assert status == 400, (
        f"{label}的 {format_name.upper()} 导出应返回 HTTP 400，实际为 HTTP {status}：{body!r}"
    )
    assert headers.get("Content-Type", "").startswith("application/json")
    error_response = json.loads(body)
    error_message = error_response.get("error") if isinstance(error_response, dict) else None
    assert isinstance(error_message, str) and error_message.strip(), (
        f"{label}的 {format_name.upper()} 导出没有清晰的 JSON 错误：{body!r}"
    )
    assert "WEBVTT" not in body.decode("utf-8", errors="replace")
    assert "00:00:00" not in error_message, (
        f"{label}的导出错误不应伪造零时间轴：{error_message}"
    )
    assert any(word in error_message for word in ("字幕", "时间")), (
        f"{label}的错误应指出字幕或时间戳问题：{error_message}"
    )


def run() -> None:
    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser()
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="transcript-subtitle-export-smoke-", dir=temporary_root
    ) as temporary:
        temporary_path = Path(temporary)
        data_dir = temporary_path / "meeting-data"
        meeting_dir = data_dir / "meetings" / MEETING_ID
        meeting_dir.mkdir(parents=True)
        transcript_path = meeting_dir / "transcript.json"
        write_record(transcript_path, SEGMENTS)

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["TMPDIR"] = str(temporary_root)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temporary_path / "server.log"
        process: subprocess.Popen[bytes] | None = None
        log_file: BinaryIO | None = None
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar())
        )
        try:
            process, log_file = start_app(port, environment, log_path)
            wait_for_server(process, base_url, log_path)

            with opener.open(f"{base_url}/", timeout=10) as response:
                page = response.read().decode("utf-8")
                assert response.status == 200
            assert 'id="export-format"' in page
            assert '<option value="srt">字幕 SRT</option>' in page
            assert '<option value="vtt">WebVTT 字幕</option>' in page
            assert 'class="button button-outline export-button"' in page
            print("[PASS] 真实 HTTP 网页提供 SRT、WebVTT 格式选择及导出入口")

            with opener.open(f"{base_url}/api/meetings", timeout=10) as response:
                meeting_list = json.loads(response.read())
                assert response.status == 200
            meetings = meeting_list.get("meetings", [])
            assert len(meetings) == 1 and meetings[0]["id"] == MEETING_ID
            assert meetings[0]["meeting_name"] == MEETING_NAME
            selected = post_json(
                opener,
                base_url,
                "/api/meetings/select",
                {"meeting_id": MEETING_ID},
            )
            assert selected.get("meeting_id") == MEETING_ID
            with opener.open(f"{base_url}/api/transcript", timeout=10) as response:
                transcript = json.loads(response.read())
                assert response.status == 200
            assert transcript["meeting_id"] == MEETING_ID
            assert transcript["segments"] == SEGMENTS
            print("[PASS] 会议列表、选择 Cookie 和转录稿上下文均正确")

            for format_name, expected_content in (
                ("srt", EXPECTED_SRT),
                ("vtt", EXPECTED_VTT),
            ):
                download_subtitle(
                    opener,
                    base_url,
                    temporary_path,
                    format_name,
                    expected_content,
                )
                print(f"[PASS] {format_name.upper()} 下载保留正文、发言人和毫秒时间轴")

            post_json(opener, base_url, "/api/transcript/save", {"segments": []})
            for format_name in ("srt", "vtt"):
                verify_invalid_export(opener, base_url, format_name, "空记录")

            print("[PASS] 空记录的 SRT、WebVTT 导出均返回清晰 HTTP 400 错误")

            invalid_records = (
                ("缺少开始时间戳", [{"end": 1.5, "text": "缺少开始时间。"}]),
                ("缺少结束时间戳", [{"start": 0.5, "text": "缺少结束时间。"}]),
            )
            for label, segments in invalid_records:
                write_record(transcript_path, segments)
                for format_name in ("srt", "vtt"):
                    verify_invalid_export(opener, base_url, format_name, label)
                print(f"[PASS] {label}时，SRT、WebVTT 导出均拒绝错误时间轴")
        finally:
            if process is not None and log_file is not None:
                stop_app(process, log_file)


if __name__ == "__main__":
    run()
