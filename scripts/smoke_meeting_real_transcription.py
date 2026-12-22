"""验证首次模型失败提示与保留文件重试后的真实浏览器转写。

运行 ``python scripts/smoke_meeting_real_transcription.py``。脚本会在 ``TMPDIR`` 下同步
锁定依赖、创建独立应用数据目录和模型缓存，先在 Hugging Face 离线模式下确认真实模型
准备失败，再切换到另一个临时模型缓存并在同一浏览器页面重试原文件。在线模型下载和
识别最长等待 15 分钟；实际耗时、日志和脱敏截图保存在 ``TMPDIR`` 下。不会安装 Chromium。
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from playwright.sync_api import Browser, BrowserContext, Page, Route


ROOT = Path(__file__).resolve().parents[1]
SOURCE_RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
POST_SYNC_FLAG = "--_real-transcription-smoke-post-sync"
MODEL_NAME = "tiny.en"
MODEL_PATH_ENV = "MTS_REAL_TRANSCRIPTION_MODEL_PATH"
ONLINE_TIMEOUT_SECONDS = 900
OFFLINE_TIMEOUT_SECONDS = 120


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def artifact_directory() -> Path:
    parent = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser()
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="meeting-real-transcription-smoke-", dir=parent))


def terminal_event(artifacts: Path, message: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}"
    with (artifacts / "terminal.log").open("a", encoding="utf-8") as terminal_log:
        terminal_log.write(line + "\n")
    print(message, flush=True)


def redact(value: str, artifacts: Path) -> str:
    replacements = (
        (str(artifacts), "<TMPDIR>/meeting-real-transcription-smoke"),
        (str(Path.home()), "<HOME>"),
        (str(ROOT), "<WORKSPACE>"),
    )
    for sensitive, replacement in replacements:
        value = value.replace(sensitive, replacement)
    return value


def write_json(path: Path, value: object, artifacts: Path) -> None:
    encoded = json.dumps(value, ensure_ascii=False, indent=2)
    path.write_text(redact(encoded, artifacts) + "\n", encoding="utf-8")


def prepare_recording(artifacts: Path) -> tuple[Path, dict[str, object]]:
    """Normalize the public fixture with real FFmpeg before the HTTP upload."""
    if not SOURCE_RECORDING.is_file():
        raise FileNotFoundError(f"找不到公开短音频 WAV fixture：{SOURCE_RECORDING}")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg is None or ffprobe is None:
        raise RuntimeError("真实转写证据需要本机同时提供 ffmpeg 和 ffprobe")

    ffmpeg_version = subprocess.run(
        [ffmpeg, "-version"], check=True, capture_output=True, text=True, timeout=30
    )
    (artifacts / "ffmpeg-version.log").write_text(
        redact(ffmpeg_version.stdout, artifacts), encoding="utf-8"
    )
    ffprobe_version = subprocess.run(
        [ffprobe, "-version"], check=True, capture_output=True, text=True, timeout=30
    )
    (artifacts / "ffprobe-version.log").write_text(
        redact(ffprobe_version.stdout, artifacts), encoding="utf-8"
    )

    normalized = artifacts / "public-short-normalized.wav"
    ffmpeg_command = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(SOURCE_RECORDING),
        "-ar",
        "16000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(normalized),
    ]
    ffmpeg_result = subprocess.run(
        ffmpeg_command, check=True, capture_output=True, text=True, timeout=120
    )
    (artifacts / "ffmpeg-normalize.log").write_text(
        redact(
            "command: "
            + " ".join(ffmpeg_command)
            + "\nstdout:\n"
            + ffmpeg_result.stdout
            + "stderr:\n"
            + ffmpeg_result.stderr,
            artifacts,
        ),
        encoding="utf-8",
    )

    ffprobe_result = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-show_entries",
            "stream=codec_name,codec_type,sample_rate,channels",
            "-of",
            "json",
            str(normalized),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    ffprobe_payload = json.loads(ffprobe_result.stdout)
    write_json(artifacts / "ffprobe.json", ffprobe_payload, artifacts)
    duration = float(ffprobe_payload["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise RuntimeError("FFmpeg 规范化后的公开短音频时长无效")
    metadata = {
        "source_fixture": "tests/fixtures/short.wav",
        "source_description": "OpenAI Whisper tests/jfk.flac 转换的公开 JFK 演说片段",
        "normalized_upload": normalized.name,
        "duration_seconds": duration,
        "ffmpeg_executable": Path(ffmpeg).name,
        "ffprobe_executable": Path(ffprobe).name,
        "ffmpeg_normalization": "16000 Hz, mono, pcm_s16le",
    }
    write_json(artifacts / "recording-preparation.json", metadata, artifacts)
    return normalized, metadata


def isolate_environment(
    artifacts: Path,
    model_cache: Path,
    *,
    offline: bool,
    model: str,
) -> dict[str, str]:
    artifacts = artifacts.resolve()
    model_cache = model_cache.resolve()
    if artifacts not in model_cache.parents:
        raise ValueError("模型缓存必须位于 TMPDIR 下的本次冒烟产物目录")
    model_cache.mkdir(parents=True, exist_ok=True)
    if any(model_cache.iterdir()):
        raise RuntimeError(f"模型缓存不是新建的空目录：{model_cache}")

    temporary_directory = artifacts / "tmp"
    temporary_directory.mkdir(exist_ok=True)
    environment = os.environ.copy()
    environment.update(
        {
            "MTS_DATA_DIR": str(artifacts / "data"),
            "MTS_MODEL_CACHE": str(model_cache),
            "MTS_MODEL": model,
            "MTS_LANGUAGE": "en",
            "TMPDIR": str(temporary_directory),
            "TMP": str(temporary_directory),
            "TEMP": str(temporary_directory),
            "XDG_CACHE_HOME": str(model_cache / "xdg"),
            "HF_HOME": str(model_cache / "hf-home"),
            "HF_HUB_CACHE": str(model_cache / "hub"),
            "HUGGINGFACE_HUB_CACHE": str(model_cache / "hub"),
            "TRANSFORMERS_CACHE": str(model_cache / "transformers"),
            "TORCH_HOME": str(model_cache / "torch"),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    for credential in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
        environment.pop(credential, None)
    if offline:
        environment["HF_HUB_OFFLINE"] = "1"
        environment["TRANSFORMERS_OFFLINE"] = "1"
    else:
        environment.pop("HF_HUB_OFFLINE", None)
        environment.pop("TRANSFORMERS_OFFLINE", None)
    return environment


def resolve_local_model_path() -> Path:
    configured = os.environ.get(MODEL_PATH_ENV)
    if not configured:
        raise RuntimeError(
            f"真实成功闭环需要本地 faster-whisper 快照；请设置 {MODEL_PATH_ENV}"
        )
    model_path = Path(configured).expanduser().resolve()
    if not model_path.is_dir():
        raise RuntimeError(f"本地 faster-whisper 模型目录不存在：{model_path}")
    required_files = ("model.bin", "config.json", "tokenizer.json")
    missing_files = [name for name in required_files if not (model_path / name).is_file()]
    if missing_files:
        raise RuntimeError(
            f"本地 faster-whisper 模型目录缺少文件：{', '.join(missing_files)}；路径：{model_path}"
        )
    return model_path


def start_app(
    port: int, environment: dict[str, str], log_path: Path
) -> tuple[subprocess.Popen[bytes], Any]:
    log_file = log_path.open("wb")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meeting_transcript_studio.cli",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env=environment,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    return process, log_file


def stop_app(process: subprocess.Popen[bytes], log_file: Any) -> int:
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    log_file.close()
    return int(process.returncode if process.returncode is not None else -1)


def wait_for_server(process: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + 45
    last_error = ""
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("正式应用在 HTTP 服务就绪前退出")
        try:
            with urllib.request.urlopen(base_url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError) as error:
            last_error = str(error)
            time.sleep(0.2)
    raise RuntimeError(f"等待正式 HTTP 服务超时：{last_error}")


def transcription_status(base_url: str, request_id: str) -> dict[str, object]:
    query = urllib.parse.urlencode({"id": request_id})
    with urllib.request.urlopen(
        f"{base_url}/api/transcription/status?{query}", timeout=10
    ) as response:
        payload = json.loads(response.read())
    if not isinstance(payload, dict):
        raise TypeError(f"转写状态响应格式错误：{payload!r}")
    return payload


def wait_for_terminal_status(
    page: Page,
    base_url: str,
    request_id: str,
    process: subprocess.Popen[bytes],
    timeout: float,
    timeline: list[dict[str, object]],
) -> dict[str, object]:
    started_at = time.monotonic()
    last_stage = None
    while time.monotonic() - started_at < timeout:
        if process.poll() is not None:
            raise RuntimeError("转写期间正式应用意外退出")
        status = transcription_status(base_url, request_id)
        stage = str(status.get("stage", "idle"))
        if stage != last_stage:
            elapsed = round(time.monotonic() - started_at, 3)
            timeline.append({"stage": stage, "elapsed_seconds": elapsed})
            last_stage = stage
        if stage in {"failed", "error", "completed", "complete", "succeeded"}:
            return status
        page.wait_for_timeout(150)
    raise TimeoutError(f"等待转写状态结束超时（{timeout:g} 秒）")


def assert_wav_segments(segments: object, duration: float) -> list[dict[str, object]]:
    if not isinstance(segments, list) or not segments:
        raise AssertionError("正式转写没有返回任何语音片段")
    normalized: list[dict[str, object]] = []
    previous_start = -math.inf
    for index, raw_segment in enumerate(segments):
        if not isinstance(raw_segment, dict):
            raise TypeError(f"转写片段 {index} 不是对象：{raw_segment!r}")
        try:
            start = float(raw_segment["start"])
            end = float(raw_segment["end"])
        except (KeyError, TypeError, ValueError) as error:
            raise AssertionError(f"转写片段 {index} 缺少有效时间戳") from error
        text = str(raw_segment.get("text", "")).strip()
        if not text:
            raise AssertionError(f"转写片段 {index} 文本为空")
        if not math.isfinite(start) or not math.isfinite(end):
            raise AssertionError(f"转写片段 {index} 时间戳不是有限数值")
        if start < 0 or end < start or end > duration + 0.05:
            raise AssertionError(
                f"转写片段 {index} 时间范围超出 WAV 时长：{start}–{end} / {duration} 秒"
            )
        if start < previous_start:
            raise AssertionError(f"转写片段 {index} 起始时间没有按顺序排列")
        previous_start = start
        normalized.append({"start": start, "end": end, "text": text})
    return normalized


def select_search_word(segments: list[dict[str, object]]) -> str:
    candidates: list[str] = []
    for segment in segments:
        for token in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", str(segment["text"])):
            candidate = token.strip("'")
            if candidate:
                candidates.append(candidate)
    if not candidates:
        raise AssertionError("真实识别片段没有可用于检索的英文词")
    return max(candidates, key=lambda candidate: (len(candidate), -candidates.index(candidate)))


def sanitize_screenshot(page: Page, artifacts: Path, screenshot_path: Path) -> None:
    page.evaluate(
        """({sensitive, replacement}) => {
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          let node;
          while ((node = walker.nextNode())) {
            node.nodeValue = node.nodeValue.replaceAll(sensitive, replacement);
          }
          for (const element of document.body.querySelectorAll('*')) {
            for (const attribute of ['title', 'aria-label', 'value']) {
              const value = element.getAttribute(attribute);
              if (value && value.includes(sensitive)) {
                element.setAttribute(attribute, value.replaceAll(sensitive, replacement));
              }
            }
          }
        }""",
        {
            "sensitive": str(artifacts),
            "replacement": "<TMPDIR>/meeting-real-transcription-smoke",
        },
    )
    page.screenshot(path=str(screenshot_path), full_page=True)


def verify_failure_state(
    page: Page, status: dict[str, object], model_cache: Path, response_status: int
) -> None:
    message = str(status.get("message") or "")
    if status.get("stage") != "failed":
        raise AssertionError(f"离线模型准备没有失败：{status!r}")
    if status.get("model") != MODEL_NAME:
        raise AssertionError(f"服务端使用了意外模型：{status.get('model')!r}")
    if Path(str(status.get("model_path") or "")).resolve() != model_cache.resolve():
        raise AssertionError(f"失败状态没有报告本次临时模型路径：{status!r}")
    if str(model_cache.resolve()) not in message:
        raise AssertionError(f"HTTP 转写失败消息没有包含模型路径：{message!r}")
    if "首次使用需要联网下载" not in message:
        raise AssertionError(f"HTTP 转写失败消息没有提供首次联网准备提示：{message!r}")
    if response_status != 500:
        raise AssertionError(f"预期离线转写 HTTP 500，实际为 {response_status}")

    page.wait_for_function(
        """() => document.querySelector('#retry-upload').hidden === false
          && document.querySelector('#transcription-progress-recovery').hidden === false""",
        timeout=10_000,
    )
    ui_message = page.locator("#transcription-progress-message").inner_text()
    recovery = page.locator("#transcription-progress-recovery").inner_text()
    if str(model_cache.resolve()) not in ui_message:
        raise AssertionError(f"网页失败消息没有展示模型路径：{ui_message!r}")
    if "重试此文件" not in page.locator("#retry-upload").inner_text():
        raise AssertionError("网页没有显示“重试此文件”按钮")
    if "重试此文件" not in recovery:
        raise AssertionError(f"网页没有显示恢复建议：{recovery!r}")


def verify_search_seek(
    page: Page, recognized_segments: list[dict[str, object]], search_word: str
) -> dict[str, object]:
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1", timeout=30_000
    )
    matching_segment = next(
        segment
        for segment in recognized_segments
        if search_word.casefold() in str(segment["text"]).casefold()
    )
    expected_start = float(matching_segment["start"])
    query_result = page.evaluate(
        """async query => {
          const response = await fetch('/api/search', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({query}),
          });
          return {status: response.status, body: await response.json()};
        }""",
        search_word,
    )
    if query_result["status"] != 200:
        raise AssertionError(f"识别词搜索 API 返回 HTTP {query_result['status']}")
    results = query_result["body"].get("results")
    if not isinstance(results, list) or not results:
        raise AssertionError(f"真实识别词没有搜索命中：{search_word!r}")
    if not any(search_word.casefold() in str(item.get("text", "")).casefold() for item in results):
        raise AssertionError(f"搜索结果没有包含识别词 {search_word!r}：{results!r}")
    result_index = next(
        index
        for index, result in enumerate(results)
        if search_word.casefold() in str(result.get("text", "")).casefold()
    )
    expected_start = float(results[result_index]["start"])

    page.locator("#search-input").fill(search_word)
    page.wait_for_function(
        "document.querySelectorAll('#search-results button[data-result-index]').length > 0",
        timeout=20_000,
    )
    buttons = page.locator("#search-results button[data-result-index]")
    if result_index >= buttons.count():
        raise AssertionError(
            f"网页搜索结果数 {buttons.count()} 小于 API 命中索引 {result_index}"
        )
    displayed_result = buttons.nth(result_index).inner_text()
    if search_word.casefold() not in displayed_result.casefold():
        raise AssertionError(f"网页搜索结果没有显示识别词：{displayed_result!r}")

    player = page.locator("#audio-player")
    duration = float(player.evaluate("audio => audio.duration"))
    offset = duration * 0.75
    if abs(offset - expected_start) < 0.1:
        offset = duration * 0.5
    player.evaluate(
        """(audio, offset) => {
          window.__realTranscriptionOffsetSeeked = false;
          audio.addEventListener('seeked', () => {
            window.__realTranscriptionOffsetSeeked = true;
          }, {once: true});
          audio.currentTime = offset;
        }""",
        offset,
    )
    page.wait_for_function("window.__realTranscriptionOffsetSeeked === true", timeout=10_000)
    player.evaluate(
        """audio => {
          window.__realTranscriptionResultSeeked = null;
          audio.addEventListener('seeked', () => {
            window.__realTranscriptionResultSeeked = audio.currentTime;
          }, {once: true});
        }"""
    )
    buttons.nth(result_index).click()
    page.wait_for_function(
        "window.__realTranscriptionResultSeeked !== null", timeout=10_000
    )
    actual_start = float(page.evaluate("window.__realTranscriptionResultSeeked"))
    if not math.isclose(actual_start, expected_start, abs_tol=0.05):
        raise AssertionError(
            f"点击搜索结果后播放器没有定位到识别片段：{actual_start} != {expected_start}"
        )
    return {
        "query": search_word,
        "result_count": len(results),
        "clicked_result_text": displayed_result,
        "expected_seek_seconds": expected_start,
        "actual_seek_seconds": actual_start,
        "audio_duration_seconds": duration,
    }


def run_browser_smoke(artifacts: Path) -> dict[str, object]:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    recording, recording_metadata = prepare_recording(artifacts)
    local_model_path: Path | None = None
    local_model_path = resolve_local_model_path()

    failure_cache = artifacts / "model-cache-offline"
    retry_cache = artifacts / "model-cache-online"
    offline_environment = isolate_environment(
        artifacts, failure_cache, offline=True, model=MODEL_NAME
    )
    online_environment = isolate_environment(
        artifacts, retry_cache, offline=False, model=str(local_model_path)
    )
    for cache in (failure_cache, retry_cache):
        if any(cache.iterdir()):
            raise AssertionError(f"模型缓存启动前应为空：{cache}")

    with wave.open(str(recording), "rb") as wav_file:
        audio_duration = wav_file.getnframes() / wav_file.getframerate()
        if audio_duration <= 0:
            raise AssertionError("真实转写 WAV fixture 时长无效")

    timeline: dict[str, list[dict[str, object]]] = {"offline": [], "online": []}
    statuses: dict[str, dict[str, object]] = {}
    browser_log: list[str] = []
    browser_errors: list[str] = []
    request_ids: list[str] = []
    upload_request_bodies: list[str] = []
    upload_responses: list[int] = []
    processes: list[tuple[subprocess.Popen[bytes], Any, Path]] = []
    browser: Browser | None = None
    context: BrowserContext | None = None
    page: Page | None = None
    playwright: Any = None
    playwright_manager: Any = None
    playwright_started = False
    app_exit_codes: list[int] = []
    timings: dict[str, object] = {"fixture_audio_seconds": audio_duration}
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    current_phase = ["offline"]

    try:
        terminal_event(
            artifacts,
            "离线阶段：使用空的 TMPDIR 模型缓存启动正式入口并上传真实 WAV。",
        )
        process, log_file = start_app(
            port, offline_environment, artifacts / "app-phase-1.raw.log"
        )
        processes.append((process, log_file, artifacts / "app-phase-1.raw.log"))
        wait_for_server(process, base_url)

        playwright_manager = sync_playwright()
        playwright = playwright_manager.start()
        playwright_started = True
        try:
            executable = Path(playwright.chromium.executable_path)
            if not executable.is_file():
                raise RuntimeError(
                    "未找到已缓存的 Playwright Chromium："
                    f"{executable}。本脚本不会安装浏览器。"
                )
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(30_000)
            expected_origin = urllib.parse.urlsplit(base_url).netloc

            def check_local_request(route: Route) -> None:
                parsed = urllib.parse.urlsplit(route.request.url)
                is_local = (
                    parsed.scheme in {"http", "https"}
                    and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
                    and parsed.netloc == expected_origin
                )
                if not is_local:
                    message = f"已阻止非本地浏览器请求：{route.request.url}"
                    browser_errors.append(message)
                    browser_log.append(message)
                    route.abort()
                    return
                browser_log.append(f"request {route.request.method} {parsed.path}")
                route.continue_()

            context.route("**/*", check_local_request)

            def record_request(request: object) -> None:
                request_url = urllib.parse.urlsplit(request.url)
                if request_url.path == "/api/transcribe":
                    request_id = request.headers.get("x-mts-transcription-id", "")
                    if request_id:
                        request_ids.append(request_id)
                        upload_request_bodies.append(request.post_data or "")
                        browser_log.append(f"upload request id={request_id}")

            def record_response(response: object) -> None:
                parsed = urllib.parse.urlsplit(response.url)
                browser_log.append(f"response {response.status} {parsed.path}")
                if parsed.path == "/api/transcribe":
                    upload_responses.append(int(response.status))
                if response.status >= 500 and not (
                    parsed.path == "/api/transcribe"
                    and current_phase[0] == "offline"
                    and response.status == 500
                ):
                    browser_errors.append(f"HTTP {response.status}：{parsed.path}")

            page.on("request", record_request)
            page.on("response", record_response)
            def record_console(message: object) -> None:
                browser_log.append(f"console.{message.type}: {message.text}")
                if message.type != "error":
                    return
                if current_phase[0] == "offline" and (
                    "500" in message.text or "Failed to load resource" in message.text
                ):
                    browser_log.append("预期离线模型失败的浏览器资源错误已记录")
                    return
                browser_errors.append(f"console.error: {message.text}")

            page.on("console", record_console)
            page.on(
                "pageerror",
                lambda error: (
                    browser_log.append(f"pageerror: {error}"),
                    browser_errors.append(f"pageerror: {error}"),
                ),
            )

            page.goto(base_url, wait_until="networkidle")
            offline_upload_started = time.monotonic()
            page.locator("#file-input").set_input_files(recording)
            page.wait_for_function(
                "document.querySelector('#transcription-progress').hidden === false",
                timeout=10_000,
            )
            deadline = time.monotonic() + 10
            while not request_ids and time.monotonic() < deadline:
                page.wait_for_timeout(100)
            if not request_ids:
                raise AssertionError("浏览器上传没有发送转写请求编号")
            offline_status = wait_for_terminal_status(
                page,
                base_url,
                request_ids[-1],
                process,
                OFFLINE_TIMEOUT_SECONDS,
                timeline["offline"],
            )
            page.wait_for_function(
                "document.querySelector('#retry-upload').hidden === false",
                timeout=10_000,
            )
            first_response_status = upload_responses[0] if upload_responses else -1
            verify_failure_state(page, offline_status, failure_cache, first_response_status)
            statuses["offline"] = offline_status
            timings["offline_model_failure_seconds"] = round(
                time.monotonic() - offline_upload_started, 3
            )
            terminal_event(
                artifacts,
                "离线阶段：确认 HTTP 模型准备失败、路径/恢复提示和保留文件重试按钮。",
            )
            sanitize_screenshot(
                page, artifacts, artifacts / "model-preparation-failure.png"
            )

            offline_exit_code = stop_app(process, log_file)
            app_exit_codes.append(offline_exit_code)
            if offline_exit_code != 0:
                raise AssertionError(f"离线阶段正式应用退出码不是 0：{offline_exit_code}")
            processes.pop()

            current_phase[0] = "online"
            terminal_event(
                artifacts,
                "在线阶段：切换到另一空的 TMPDIR 模型缓存，保留页面并点击原文件重试。",
            )
            online_process, online_log_file = start_app(
                port, online_environment, artifacts / "app-phase-2.raw.log"
            )
            processes.append(
                (online_process, online_log_file, artifacts / "app-phase-2.raw.log")
            )
            wait_for_server(online_process, base_url)
            page.wait_for_function(
                "document.querySelector('#retry-upload').hidden === false",
                timeout=10_000,
            )
            page.locator("#retry-upload").click()
            online_upload_started = time.monotonic()
            page.wait_for_function(
                "document.querySelector('#retry-upload').hidden === true",
                timeout=10_000,
            )
            if len(request_ids) < 2:
                deadline = time.monotonic() + 5
                while len(request_ids) < 2 and time.monotonic() < deadline:
                    page.wait_for_timeout(100)
            if len(request_ids) < 2:
                raise AssertionError("点击重试后浏览器没有重新上传保留的 WAV")
            if len(upload_request_bodies) < 2 or recording.name not in upload_request_bodies[-1]:
                raise AssertionError("成功重试的 multipart 请求没有复用首次上传的 WAV")

            online_status = wait_for_terminal_status(
                page,
                base_url,
                request_ids[-1],
                online_process,
                ONLINE_TIMEOUT_SECONDS,
                timeline["online"],
            )
            if online_status.get("stage") not in {"completed", "complete", "succeeded"}:
                raise AssertionError(f"真实在线转写未成功完成：{online_status!r}")
            statuses["online"] = online_status
            page.wait_for_function(
                "document.querySelectorAll('#segment-list .segment').length > 0",
                timeout=30_000,
            )
            page.wait_for_function(
                "document.querySelector('#audio-player').readyState >= 1",
                timeout=30_000,
            )
            response_statuses = upload_responses[-2:]
            if len(response_statuses) != 2 or response_statuses != [500, 200]:
                raise AssertionError(
                    f"预期首次失败/重试成功的 HTTP 状态为 [500, 200]，实际 {response_statuses}"
                )

            record = page.evaluate(
                """async () => {
                  const response = await fetch('/api/transcript');
                  return {status: response.status, body: await response.json()};
                }"""
            )
            if record["status"] != 200:
                raise AssertionError(f"成功转写后的 transcript API 返回 HTTP {record['status']}")
            recognized_segments = assert_wav_segments(
                record["body"].get("segments"), audio_duration
            )
            search_word = select_search_word(recognized_segments)
            timings["recognized_search_word"] = search_word
            timings["online_upload_and_transcription_seconds"] = round(
                time.monotonic() - online_upload_started, 3
            )
            stage_times = {
                str(item["stage"]): float(item["elapsed_seconds"])
                for item in timeline["online"]
            }
            if "preparing_model" in stage_times and "processing_audio" in stage_times:
                timings["model_download_and_prepare_seconds"] = round(
                    stage_times["processing_audio"] - stage_times["preparing_model"], 3
                )
            if "processing_audio" in stage_times and "transcribing" in stage_times:
                timings["audio_processing_seconds"] = round(
                    stage_times["transcribing"] - stage_times["processing_audio"], 3
                )
            if "transcribing" in stage_times and "saving" in stage_times:
                timings["transcription_seconds"] = round(
                    stage_times["saving"] - stage_times["transcribing"], 3
                )
            seek_result = verify_search_seek(page, recognized_segments, search_word)
            if browser_errors:
                raise AssertionError("检测到浏览器错误：\n" + "\n".join(browser_errors))
            sanitize_screenshot(page, artifacts, artifacts / "real-transcription-search.png")

            online_exit_code = stop_app(online_process, online_log_file)
            app_exit_codes.append(online_exit_code)
            if online_exit_code != 0:
                raise AssertionError(f"在线阶段正式应用退出码不是 0：{online_exit_code}")
            processes.pop()

            return {
                "statuses": statuses,
                "timings": timings,
                "timeline": timeline,
                "recognized_segments": recognized_segments,
                "search_and_seek": seek_result,
                "app_exit_codes": app_exit_codes,
                "recording": recording_metadata,
                "model_path": str(local_model_path),
            }
        finally:
            if page is not None:
                try:
                    if not (artifacts / "real-transcription-search.png").exists():
                        sanitize_screenshot(
                            page, artifacts, artifacts / "failure-state.png"
                        )
                except (OSError, PlaywrightError):
                    pass
            for resource in (context, browser):
                if resource is not None:
                    try:
                        resource.close()
                    except PlaywrightError:
                        pass
            if playwright_started:
                try:
                    playwright.stop()
                except PlaywrightError:
                    pass
                playwright_started = False
    finally:
        for process, log_file, _ in reversed(processes):
            try:
                app_exit_codes.append(stop_app(process, log_file))
            except (OSError, subprocess.SubprocessError):
                if not log_file.closed:
                    log_file.close()

        for _, _, raw_log in processes:
            if raw_log.exists():
                raw_text = raw_log.read_text(encoding="utf-8", errors="replace")
                raw_log.with_suffix("").write_text(
                    redact(raw_text, artifacts), encoding="utf-8"
                )
                raw_log.unlink()
        for raw_log in (artifacts / "app-phase-1.raw.log", artifacts / "app-phase-2.raw.log"):
            if raw_log.exists():
                raw_text = raw_log.read_text(encoding="utf-8", errors="replace")
                raw_log.with_suffix("").write_text(
                    redact(raw_text, artifacts), encoding="utf-8"
                )
                raw_log.unlink()
        (artifacts / "browser.log").write_text(
            redact("\n".join(browser_log) + ("\n" if browser_log else ""), artifacts),
            encoding="utf-8",
        )
        (artifacts / "browser-errors.txt").write_text(
            redact("\n".join(browser_errors) + ("\n" if browser_errors else "none\n"), artifacts),
            encoding="utf-8",
        )
        timings["app_exit_codes"] = app_exit_codes
        write_json(artifacts / "timings.json", timings, artifacts)
        write_json(artifacts / "status-details.json", statuses, artifacts)
        write_json(artifacts / "stage-timeline.json", timeline, artifacts)
        write_json(
            artifacts / "environment.json",
            {
                "model": MODEL_NAME,
                "online_model_path": str(local_model_path) if local_model_path else None,
                "language": "en",
                "data_dir": str(artifacts / "data"),
                "offline_model_cache": str(failure_cache),
                "online_model_cache": str(retry_cache),
                "browser": "existing Playwright Chromium only",
                "offline_flags_first_phase": True,
                "offline_flags_removed_for_retry": True,
                "secrets_logged": False,
            },
            artifacts,
        )


def sync_dependencies_and_reexec() -> int:
    artifacts = artifact_directory()
    terminal_event(artifacts, f"临时依赖和证据目录：{artifacts}")
    environment = os.environ.copy()
    environment["TMPDIR"] = str(artifacts)
    environment["TMP"] = str(artifacts)
    environment["TEMP"] = str(artifacts)
    environment["UV_PROJECT_ENVIRONMENT"] = str(artifacts / ".venv")
    environment["UV_CACHE_DIR"] = str(artifacts / "uv-cache")
    sync_started = time.monotonic()
    sync_log_path = artifacts / "uv-sync.log"
    uv = shutil.which("uv", path=environment.get("PATH"))
    if uv is None:
        sync_code = 127
        sync_log_path.write_text("PATH 中找不到 uv 可执行文件\n", encoding="utf-8")
    else:
        with sync_log_path.open("wb") as sync_log:
            sync_code = subprocess.run(
                [uv, "sync", "--locked", "--extra", "browser-smoke"],
                cwd=ROOT,
                env=environment,
                stdout=sync_log,
                stderr=subprocess.STDOUT,
                check=False,
            ).returncode
    sync_elapsed = round(time.monotonic() - sync_started, 3)
    write_json(
        artifacts / "bootstrap.json",
        {"uv_sync_exit_code": sync_code, "uv_sync_seconds": sync_elapsed},
        artifacts,
    )
    terminal_event(artifacts, f"临时依赖同步完成，退出码 {sync_code}，耗时 {sync_elapsed} 秒。")
    if sync_code != 0:
        (artifacts / "smoke-status.txt").write_text("failed: dependency sync\n", encoding="utf-8")
        print(f"依赖同步失败；终端日志：{artifacts / 'terminal.log'}", file=sys.stderr)
        return sync_code or 1

    python = artifacts / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        (artifacts / "smoke-status.txt").write_text("failed: isolated Python missing\n", encoding="utf-8")
        raise RuntimeError(f"锁定依赖同步后找不到隔离 Python：{python}")
    environment["REAL_TRANSCRIPTION_SMOKE_ARTIFACTS"] = str(artifacts)
    environment["REAL_TRANSCRIPTION_SMOKE_BOOTSTRAP_SECONDS"] = str(sync_elapsed)
    os.execve(str(python), [str(python), str(Path(__file__).resolve()), POST_SYNC_FLAG], environment)
    return 1


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] != POST_SYNC_FLAG:
        try:
            return sync_dependencies_and_reexec()
        except Exception as error:  # noqa: BLE001 - preserve failure evidence for all setup errors.
            print(f"真实转写冒烟测试准备失败：{type(error).__name__}: {error}", file=sys.stderr)
            return 1

    artifact_value = os.environ.get("REAL_TRANSCRIPTION_SMOKE_ARTIFACTS")
    if not artifact_value:
        print("缺少真实转写冒烟测试产物目录", file=sys.stderr)
        return 2
    artifacts = Path(artifact_value)
    terminal_event(
        artifacts,
        "真实转写冒烟开始；tiny.en 在线下载/准备耗时因网络而异，最多等待 15 分钟。",
    )
    try:
        result = run_browser_smoke(artifacts)
        result["dependency_sync_seconds"] = float(
            os.environ.get("REAL_TRANSCRIPTION_SMOKE_BOOTSTRAP_SECONDS", "0")
        )
        write_json(artifacts / "result.json", result, artifacts)
        (artifacts / "smoke-status.txt").write_text("passed\n", encoding="utf-8")
        terminal_event(artifacts, "真实转写、识别词搜索和播放器跳转均通过。")
        terminal_event(artifacts, f"证据目录：{artifacts}")
        return 0
    except Exception as error:  # noqa: BLE001 - required smoke failures must remain nonzero.
        safe_message = redact(f"{type(error).__name__}: {error}", artifacts)
        (artifacts / "failure.txt").write_text(safe_message + "\n", encoding="utf-8")
        (artifacts / "smoke-status.txt").write_text("failed\n", encoding="utf-8")
        terminal_event(artifacts, f"真实转写冒烟失败：{safe_message}")
        terminal_event(artifacts, f"失败证据目录：{artifacts}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
