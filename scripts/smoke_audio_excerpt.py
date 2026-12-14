"""通过真实 Chromium 页面验证 WAV 音频摘录导出。

需要安装 browser-smoke 依赖、Chromium、FFmpeg 和 ffprobe：
    uv sync --locked --extra browser-smoke
    uv run python scripts/smoke_audio_excerpt.py

脚本使用本机已有的 Playwright Chromium 浏览器，不会下载浏览器。

脚本先确认无录音时不显示摘录按钮，再通过本地测试数据准备一段合成 WAV，
并使用正式网页、服务端和浏览器下载流程验证摘录内容及源记录完整性。
运行产物保存在临时目录中，也可通过 --artifacts-dir 指定目录。
"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import wave
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 48_000
RECORDING_DURATION = 12.0
EXCERPT_START = 7.0
EXCERPT_END = 9.5
DOWNLOAD_START = 6.5
DOWNLOAD_END = 8.5
MEETING_NAME = "音频摘录冒烟"
MISSING_SOURCE_CONSOLE_ERROR = (
    "Failed to load resource: the server responded with a status of 400 (Bad Request)"
)


def record_console_error(
    message: object,
    browser_errors: list[str],
    expected_missing_source_console_error: dict[str, object],
) -> None:
    if message.type != "error":
        return
    message_text = message.text
    if (
        expected_missing_source_console_error["active"]
        and message_text == MISSING_SOURCE_CONSOLE_ERROR
    ):
        messages = expected_missing_source_console_error["messages"]
        assert isinstance(messages, list)
        location = message.location
        messages.append({"text": message_text, "url": location.get("url", "")})
        return
    browser_errors.append(f"console.error: {message_text}")


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(port: int, environment: dict[str, str], log_path: Path) -> subprocess.Popen[bytes]:
    command = [
        sys.executable,
        "-m",
        "meeting_transcript_studio.cli",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    log_file = log_path.open("wb")
    process = subprocess.Popen(
        command,
        cwd=ROOT,
        env=environment,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    process._smoke_log_file = log_file  # type: ignore[attr-defined]
    return process


def stop_app(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    log_file = getattr(process, "_smoke_log_file", None)
    if log_file:
        log_file.close()


def wait_for_server(process: subprocess.Popen[bytes], url: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("网页服务意外退出，请检查服务日志。")
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时。")


def create_synthetic_recording(path: Path) -> None:
    """生成前 6 秒 440 Hz、后 6 秒 880 Hz 的单声道 PCM 测试录音。"""
    samples = array.array(
        "h",
        (
            int(12_000 * math.sin(2 * math.pi * (440 if index < SAMPLE_RATE * 6 else 880) * index / SAMPLE_RATE))
            for index in range(int(SAMPLE_RATE * RECORDING_DURATION))
        ),
    )
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(path), "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(SAMPLE_RATE)
        recording.writeframes(samples.tobytes())


def prepare_meeting(data_dir: Path, audio_path: Path) -> Path:
    audio_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(audio_path, data_dir / audio_name)
    transcript = {
        "segments": [
            {"start": 0.0, "end": 2.0, "text": "低频测试片段。", "speaker": "发言人甲"},
            {"start": EXCERPT_START, "end": EXCERPT_END, "text": "高频摘录测试片段。", "speaker": "发言人甲"},
        ],
        "chapter_markers": [],
        "speakers": ["发言人甲"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": RECORDING_DURATION,
        "meeting_name": MEETING_NAME,
        "meeting_date": "2026-12-14",
        "minutes_summary": "",
        "topic_chapters": None,
        "topic_chapters_generated": False,
    }
    transcript_path = data_dir / "transcript.json"
    transcript_path.write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (data_dir / "action_items.json").write_text("[]\n", encoding="utf-8")
    return data_dir / audio_name


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def probe_wav(path: Path) -> tuple[float, int, int, str]:
    if shutil.which("ffprobe") is None:
        raise RuntimeError("找不到 ffprobe，请安装 FFmpeg。")
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,sample_rate,channels",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    metadata = json.loads(result.stdout)
    streams = metadata.get("streams", [])
    if not streams:
        raise AssertionError("下载文件中没有可读取的音频流。")
    stream = streams[0]
    duration = float(metadata["format"]["duration"])
    return duration, int(stream["sample_rate"]), int(stream["channels"]), str(stream["codec_name"])


def zero_crossing_frequency(path: Path) -> float:
    with wave.open(str(path), "rb") as excerpt:
        if excerpt.getsampwidth() != 2 or excerpt.getnchannels() != 1:
            raise AssertionError("下载片段不是 16 位单声道 PCM WAV。")
        sample_rate = excerpt.getframerate()
        samples = array.array("h", excerpt.readframes(excerpt.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    crossings = sum((left < 0) != (right < 0) for left, right in pairwise(samples))
    return crossings * sample_rate / (2 * len(samples))


def verify_download(path: Path, expected_start: float, expected_end: float) -> dict[str, object]:
    duration, sample_rate, channels, codec = probe_wav(path)
    assert abs(duration - (expected_end - expected_start)) < 0.08, (
        f"下载片段时长不正确：{duration:.3f} 秒。"
    )
    assert sample_rate == SAMPLE_RATE, f"下载采样率不正确：{sample_rate} Hz。"
    assert channels == 1, f"下载声道数不正确：{channels}。"
    assert codec == "pcm_s16le", f"下载编码不是 PCM WAV：{codec}。"
    frequency = zero_crossing_frequency(path)
    assert abs(frequency - 880) < 20, f"下载音频不是请求的高频区间：估算 {frequency:.1f} Hz。"
    return {
        "duration_seconds": duration,
        "sample_rate_hz": sample_rate,
        "channels": channels,
        "codec": codec,
        "estimated_frequency_hz": round(frequency, 1),
    }


def test_export(
    page: Page,
    base_url: str,
    data_dir: Path,
    artifacts_dir: Path,
    expected_missing_source_console_error: dict[str, object],
) -> tuple[Path, dict[str, object]]:
    page.goto(base_url, wait_until="networkidle")
    assert page.locator("#segment-list .segment").count() == 0
    missing_audio_export_buttons = page.locator(
        "#segment-list button[data-export-excerpt]"
    ).count()
    assert missing_audio_export_buttons == 0, (
        "没有录音时不应显示摘录导出入口。"
    )

    synthetic_recording = artifacts_dir / "synthetic-source.wav"
    create_synthetic_recording(synthetic_recording)
    source_path = prepare_meeting(data_dir, synthetic_recording)
    transcript_path = data_dir / "transcript.json"
    action_items_path = data_dir / "action_items.json"

    page.reload(wait_until="networkidle")
    page.wait_for_function(
        "document.querySelectorAll('#segment-list .segment').length === 2",
        timeout=30_000,
    )
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=30_000,
    )
    first_row = page.locator('#segment-list .segment[data-index="0"]')
    second_row = page.locator('#segment-list .segment[data-index="1"]')
    assert first_row.locator("button[data-export-excerpt]").count() == 1
    assert second_row.locator("button[data-export-excerpt]").count() == 1

    second_row.locator("button[data-export-excerpt]").click()
    dialog = page.locator("#audio-excerpt-dialog")
    assert dialog.evaluate("element => element.open"), "摘录弹窗没有打开。"
    start_input = page.locator("#quote-wav-start")
    end_input = page.locator("#quote-wav-end")
    assert float(start_input.input_value()) == EXCERPT_START, "默认开始时间没有使用片段起点。"
    assert float(end_input.input_value()) == EXCERPT_END, "默认结束时间没有使用片段终点。"

    audio_quote_requests: list[object] = []
    page.on(
        "request",
        lambda request: audio_quote_requests.append(request)
        if request.method == "POST" and request.url == f"{base_url}/api/audio-quote"
        else None,
    )
    page.locator("#audio-excerpt-form").evaluate("form => { form.noValidate = true; }")
    end_input.fill(str(RECORDING_DURATION + 1))
    page.locator("#download-quote-wav").click()
    page.wait_for_function(
        "document.querySelector('#quote-wav-status').textContent.includes('结束时间不能超过录音时长')",
        timeout=5_000,
    )
    assert not audio_quote_requests, "结束时间超出录音时长时不应发送摘录请求。"
    out_of_range_message = page.locator("#quote-wav-status").inner_text()
    failure_scenarios = [
        {
            "scenario": "no_source_recording",
            "export_button_count": missing_audio_export_buttons,
            "passed": missing_audio_export_buttons == 0,
        },
        {
            "scenario": "excerpt_end_exceeds_recording",
            "message": out_of_range_message,
            "api_request_count": len(audio_quote_requests),
            "passed": not audio_quote_requests,
        },
    ]

    end_input.fill(str(EXCERPT_END))
    baseline_hashes = {
        "source": sha256(source_path),
        "transcript": sha256(transcript_path),
        "action_items": sha256(action_items_path),
    }

    source_path.unlink()
    requests_before_missing_source = len(audio_quote_requests)
    try:
        with page.expect_response(
            lambda response: response.url == f"{base_url}/api/audio-quote"
            and response.request.method == "POST",
            timeout=10_000,
        ) as missing_source_response:
            expected_missing_source_console_error["active"] = True
            try:
                page.locator("#download-quote-wav").click()
                page.wait_for_function(
                    "document.querySelector('#quote-wav-status').textContent.includes('源录音文件不存在')",
                    timeout=10_000,
                )
            finally:
                expected_missing_source_console_error["active"] = False
        response = missing_source_response.value
        assert response.status == 400, f"缺失源录音应返回 HTTP 400，实际为 {response.status}。"
        missing_source_message = response.json().get("error", "")
        assert "源录音文件不存在" in missing_source_message, (
            "缺失源录音的 HTTP 错误响应没有包含预期中文提示。"
        )
        missing_source_request_count = len(audio_quote_requests) - requests_before_missing_source
        assert missing_source_request_count == 1, (
            "缺失源录音验证应只发送一次 WAV 摘录请求。"
        )
        failure_scenarios.append(
            {
                "scenario": "source_recording_missing_after_selection",
                "http_status": response.status,
                "message": missing_source_message,
                "api_request_count": missing_source_request_count,
                "passed": response.status == 400 and missing_source_request_count == 1,
            }
        )
    finally:
        shutil.copyfile(synthetic_recording, source_path)

    start_input.fill(str(DOWNLOAD_START))
    end_input.fill(str(DOWNLOAD_END))
    download_dir = artifacts_dir / "downloads"
    download_dir.mkdir(exist_ok=True)
    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#download-quote-wav").click()
    download = download_event.value
    assert download.suggested_filename.endswith(".wav"), (
        f"浏览器下载文件名没有 WAV 扩展名：{download.suggested_filename}。"
    )
    downloaded_path = download_dir / download.suggested_filename
    download.save_as(downloaded_path)
    page.wait_for_function(
        "document.querySelector('#quote-wav-status').textContent === 'WAV 摘录已下载。'",
        timeout=10_000,
    )

    download_metadata = verify_download(downloaded_path, DOWNLOAD_START, DOWNLOAD_END)
    final_hashes = {
        "source": sha256(source_path),
        "transcript": sha256(transcript_path),
        "action_items": sha256(action_items_path),
    }
    assert final_hashes == baseline_hashes, "导出 WAV 摘录时修改了会议文件。"
    page.screenshot(path=artifacts_dir / "page.png", full_page=True)
    return downloaded_path, {
        "failure_scenarios": failure_scenarios,
        "download": {
            "filename": downloaded_path.name,
            "start_seconds": DOWNLOAD_START,
            "end_seconds": DOWNLOAD_END,
            **download_metadata,
        },
        "meeting_files_unchanged": final_hashes == baseline_hashes,
    }


def run(artifacts_dir: Path | None = None) -> None:
    if shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None:
        raise RuntimeError("音频摘录冒烟需要安装 FFmpeg 和 ffprobe。")
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke`，"
            "并确认本机已有 Playwright Chromium 浏览器。"
        ) from error

    if artifacts_dir is None:
        temp_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
        temp_root.mkdir(parents=True, exist_ok=True)
        artifacts_dir = Path(tempfile.mkdtemp(prefix="audio-excerpt-smoke-", dir=temp_root))
    else:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
    data_dir = artifacts_dir / "meeting-data"
    if data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir()
    log_path = artifacts_dir / "server.log"
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment["MTS_DATA_DIR"] = str(data_dir)
    app: subprocess.Popen[bytes] | None = None
    browser = None
    context = None
    page = None
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            browser_errors: list[str] = []
            expected_missing_source_console_error: dict[str, object] = {
                "active": False,
                "messages": [],
            }
            page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
            page.on(
                "console",
                lambda message: record_console_error(
                    message, browser_errors, expected_missing_source_console_error
                ),
            )
            page.on(
                "response",
                lambda response: browser_errors.append(
                    f"HTTP {response.status}: {response.url}"
                )
                if response.status >= 500
                else None,
            )
            app = start_app(port, environment, log_path)
            wait_for_server(app, base_url)
            downloaded_path, evidence = test_export(
                page,
                base_url,
                data_dir,
                artifacts_dir,
                expected_missing_source_console_error,
            )
            assert not browser_errors, "浏览器检查发现错误事件：\n" + "\n".join(browser_errors)
            evidence["browser_errors"] = browser_errors
        finally:
            if page is not None and not page.is_closed():
                try:
                    page.screenshot(path=artifacts_dir / "page.png", full_page=True)
                except PlaywrightError as screenshot_error:
                    print(f"无法保存浏览器截图：{screenshot_error}", file=sys.stderr)
            if context is not None:
                context.close()
            if browser is not None:
                browser.close()
            if app is not None:
                stop_app(app)
    if log_path.is_file():
        log = log_path.read_text(encoding="utf-8", errors="replace")
        if "Traceback" in log:
            raise RuntimeError(f"网页服务日志包含异常：\n{log}")
    (artifacts_dir / "smoke-evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("通过：无录音状态、摘录默认时间、负向场景、浏览器 WAV 下载及会议文件完整性检查。")
    print(f"下载文件：{downloaded_path}")
    print(f"冒烟产物目录：{artifacts_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        help="指定保留源录音、浏览器下载、截图和服务日志的目录。",
    )
    run(artifacts_dir=parser.parse_args().artifacts_dir)
