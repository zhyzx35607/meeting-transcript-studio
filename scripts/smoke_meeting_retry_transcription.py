"""验证应用重启后使用服务端保留音频重试真实转写。

运行 ``uv run --locked python scripts/smoke_meeting_retry_transcription.py --launch --model tiny``。
冒烟测试使用公开的 ``tests/fixtures/short.wav``，在 ``TMPDIR`` 下创建独立数据目录，
先在空的离线模型缓存中制造模型准备失败，再重启应用并在同一浏览器页面重试原任务。
成功重试需要可用的 ``MTS_REAL_TRANSCRIPTION_MODEL_PATH`` 本地模型或可联网下载的模型。
脚本使用已安装的 Playwright Chromium，不会安装浏览器。日志、JSON 证据和脱敏截图
保存在本次创建的 ``TMPDIR`` 目录中。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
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
MODEL_PATH_ENV = "MTS_REAL_TRANSCRIPTION_MODEL_PATH"
OFFLINE_TIMEOUT_SECONDS = 120
ONLINE_TIMEOUT_SECONDS = 900
TERMINAL_STAGES = {"failed", "error", "completed", "complete", "succeeded"}


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def artifact_directory() -> Path:
    parent = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser()
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="meeting-retry-transcription-smoke-", dir=parent))


def redact(value: str, artifacts: Path, extra_sensitive: tuple[str, ...] = ()) -> str:
    replacements = [
        (str(artifacts), "<TMPDIR>/meeting-retry-transcription-smoke"),
        (str(Path.home()), "<HOME>"),
        (str(ROOT), "<WORKSPACE>"),
    ]
    replacements.extend((sensitive, "<LOCAL_MODEL>") for sensitive in extra_sensitive if sensitive)
    for sensitive, replacement in replacements:
        value = value.replace(sensitive, replacement)
    return value


def write_json(
    path: Path, value: object, artifacts: Path, extra_sensitive: tuple[str, ...] = ()
) -> None:
    encoded = json.dumps(value, ensure_ascii=False, indent=2)
    path.write_text(redact(encoded, artifacts, extra_sensitive) + "\n", encoding="utf-8")


def terminal_event(artifacts: Path, message: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}"
    with (artifacts / "terminal.log").open("a", encoding="utf-8") as terminal_log:
        terminal_log.write(line + "\n")
    print(message, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def isolated_environment(
    artifacts: Path,
    data_dir: Path,
    model_cache: Path,
    *,
    model: str,
    offline: bool,
) -> dict[str, str]:
    artifacts = artifacts.resolve()
    data_dir = data_dir.resolve()
    model_cache = model_cache.resolve()
    if artifacts not in data_dir.parents or artifacts not in model_cache.parents:
        raise ValueError("冒烟测试数据目录和模型缓存必须位于 TMPDIR 产物目录下")
    data_dir.mkdir(parents=True, exist_ok=True)
    model_cache.mkdir(parents=True, exist_ok=True)
    temporary_directory = artifacts / "tmp"
    temporary_directory.mkdir(exist_ok=True)
    environment = os.environ.copy()
    environment.update(
        {
            "MTS_DATA_DIR": str(data_dir),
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


def resolve_retry_model(model_name: str) -> tuple[str, Path | None, str | None]:
    configured = os.environ.get(MODEL_PATH_ENV)
    if not configured:
        return model_name, None, None
    model_path = Path(configured).expanduser().resolve()
    required_files = ("model.bin", "config.json", "tokenizer.json")
    if model_path.is_dir() and all((model_path / name).is_file() for name in required_files):
        return str(model_path), model_path, None
    return model_name, None, "configured local model path is missing required faster-whisper files"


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
    base_url: str,
    request_id: str,
    process: subprocess.Popen[bytes],
    timeout: float,
    timeline: list[dict[str, object]],
) -> dict[str, object]:
    started_at = time.monotonic()
    last_stage: str | None = None
    while time.monotonic() - started_at < timeout:
        if process.poll() is not None:
            raise RuntimeError("转写期间正式应用意外退出")
        status = transcription_status(base_url, request_id)
        stage = str(status.get("stage", "idle"))
        if stage != last_stage:
            timeline.append({"stage": stage, "elapsed_seconds": round(time.monotonic() - started_at, 3)})
            last_stage = stage
        if stage in TERMINAL_STAGES:
            return status
        time.sleep(0.15)
    raise TimeoutError(f"等待转写状态结束超时（{timeout:g} 秒）")


def assert_segments(segments: object, duration: float) -> list[dict[str, object]]:
    if not isinstance(segments, list) or not segments:
        raise AssertionError("正式转写没有返回任何语音片段")
    normalized: list[dict[str, object]] = []
    previous_start = -math.inf
    for index, raw_segment in enumerate(segments):
        if not isinstance(raw_segment, dict):
            raise TypeError(f"转写片段 {index} 不是对象")
        try:
            start = float(raw_segment["start"])
            end = float(raw_segment["end"])
        except (KeyError, TypeError, ValueError) as error:
            raise AssertionError(f"转写片段 {index} 缺少有效时间戳") from error
        segment_text = str(raw_segment.get("text", "")).strip()
        if not segment_text or not math.isfinite(start) or not math.isfinite(end):
            raise AssertionError(f"转写片段 {index} 没有有效文本或时间戳")
        if start < 0 or end < start or end > duration + 0.05 or start < previous_start:
            raise AssertionError(f"转写片段 {index} 的时间范围无效：{start}–{end} / {duration}")
        previous_start = start
        normalized.append({"start": start, "end": end, "text": segment_text})
    return normalized


def select_search_word(segments: list[dict[str, object]]) -> str:
    candidates = [
        token.strip("'")
        for segment in segments
        for token in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", str(segment["text"]))
        if token.strip("'")
    ]
    if not candidates:
        raise AssertionError("真实识别片段没有可用于检索的英文词")
    return max(candidates, key=lambda candidate: (len(candidate), -candidates.index(candidate)))


def sanitize_screenshot(page: Page, artifacts: Path, path: Path) -> None:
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
            "replacement": "<TMPDIR>/meeting-retry-transcription-smoke",
        },
    )
    page.screenshot(path=str(path), full_page=True)


def verify_initial_failure(
    page: Page, status: dict[str, object], model: str, model_cache: Path, response_code: int
) -> None:
    message = str(status.get("message") or "")
    if status.get("stage") != "failed":
        raise AssertionError(f"空离线缓存中的模型准备没有失败：{status!r}")
    if status.get("model") != model:
        raise AssertionError(f"首次转写使用了意外模型：{status.get('model')!r}")
    if Path(str(status.get("model_path") or "")).resolve() != model_cache.resolve():
        raise AssertionError(f"首次失败状态没有报告本次空模型缓存路径：{status!r}")
    if str(model_cache.resolve()) not in message or "首次使用需要联网下载" not in message:
        raise AssertionError(f"首次失败没有报告模型准备错误及路径：{message!r}")
    if response_code != 500:
        raise AssertionError(f"预期首次转写 HTTP 500，实际为 {response_code}")
    page.wait_for_function(
        "document.querySelector('#retry-upload').hidden === false", timeout=10_000
    )
    if "用保留音频重试" not in page.locator("#retry-upload").inner_text():
        raise AssertionError("网页没有显示“用保留音频重试”按钮")


def verify_search_and_seek(
    page: Page, segments: list[dict[str, object]], search_word: str
) -> dict[str, object]:
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1", timeout=30_000
    )
    result_payload = page.evaluate(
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
    if result_payload["status"] != 200:
        raise AssertionError(f"识别词搜索 API 返回 HTTP {result_payload['status']}")
    results = result_payload["body"].get("results")
    if not isinstance(results, list) or not results:
        raise AssertionError(f"真实识别词没有搜索命中：{search_word!r}")
    matches = [
        item for item in results if search_word.casefold() in str(item.get("text", "")).casefold()
    ]
    if not matches:
        raise AssertionError(f"搜索结果没有包含识别词 {search_word!r}")
    result_index = results.index(matches[0])
    expected_start = float(matches[0]["start"])

    page.locator("#search-input").fill(search_word)
    page.wait_for_function(
        "document.querySelectorAll('#search-results button[data-result-index]').length > 0",
        timeout=20_000,
    )
    buttons = page.locator("#search-results button[data-result-index]")
    if result_index >= buttons.count():
        raise AssertionError("网页搜索结果少于 API 搜索结果")
    result_text = buttons.nth(result_index).inner_text()
    if search_word.casefold() not in result_text.casefold():
        raise AssertionError(f"网页搜索结果没有显示识别词：{result_text!r}")

    player = page.locator("#audio-player")
    duration = float(player.evaluate("audio => audio.duration"))
    offset = duration * 0.75
    if abs(offset - expected_start) < 0.1:
        offset = duration * 0.5
    player.evaluate(
        """(audio, seekTo) => {
          window.__retrySmokeOffsetSeeked = false;
          audio.addEventListener('seeked', () => {
            window.__retrySmokeOffsetSeeked = true;
          }, {once: true});
          audio.currentTime = seekTo;
        }""",
        offset,
    )
    page.wait_for_function("window.__retrySmokeOffsetSeeked === true", timeout=10_000)
    player.evaluate(
        """audio => {
          window.__retrySmokeResultSeeked = null;
          audio.addEventListener('seeked', () => {
            window.__retrySmokeResultSeeked = audio.currentTime;
          }, {once: true});
        }"""
    )
    buttons.nth(result_index).click()
    page.wait_for_function("window.__retrySmokeResultSeeked !== null", timeout=10_000)
    actual_start = float(page.evaluate("window.__retrySmokeResultSeeked"))
    if not math.isclose(actual_start, expected_start, abs_tol=0.05):
        raise AssertionError(f"点击搜索结果后未定位到识别片段：{actual_start} != {expected_start}")
    return {
        "query": search_word,
        "result_count": len(results),
        "clicked_result_text": result_text,
        "expected_seek_seconds": expected_start,
        "actual_seek_seconds": actual_start,
        "audio_duration_seconds": duration,
    }


def run_smoke(artifacts: Path, model_name: str) -> dict[str, object]:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    if not SOURCE_RECORDING.is_file():
        raise FileNotFoundError(f"找不到公开短音频 WAV fixture：{SOURCE_RECORDING}")
    with wave.open(str(SOURCE_RECORDING), "rb") as wav_file:
        duration = wav_file.getnframes() / wav_file.getframerate()
    if duration <= 0:
        raise AssertionError("公开短音频 WAV fixture 时长无效")
    source_sha256 = sha256_file(SOURCE_RECORDING)

    retry_model, local_model_path, local_model_fallback = resolve_retry_model(model_name)
    data_dir = artifacts / "data"
    offline_cache = artifacts / "model-cache-offline"
    retry_cache = artifacts / "model-cache-retry"
    offline_environment = isolated_environment(
        artifacts, data_dir, offline_cache, model=model_name, offline=True
    )
    retry_environment = isolated_environment(
        artifacts,
        data_dir,
        retry_cache,
        model=retry_model,
        offline=False,
    )
    for cache in (offline_cache, retry_cache):
        if any(cache.iterdir()):
            raise AssertionError(f"模型缓存启动前应为空：{cache}")

    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    processes: list[tuple[subprocess.Popen[bytes], Any, Path]] = []
    browser_log: list[str] = []
    browser_errors: list[str] = []
    upload_requests: list[dict[str, object]] = []
    retry_requests: list[dict[str, object]] = []
    transcribe_responses: list[int] = []
    timeline: dict[str, list[dict[str, object]]] = {"offline": [], "retry": []}
    statuses: dict[str, dict[str, object]] = {}
    browser: Browser | None = None
    context: BrowserContext | None = None
    page: Page | None = None
    playwright_manager: Any = None
    playwright: Any = None
    app_exit_codes: list[int] = []
    request_id = ""
    retained_path: Path | None = None
    timings: dict[str, object] = {"fixture_audio_seconds": duration}
    model_path_to_redact = str(local_model_path) if local_model_path else ""
    current_phase = ["offline"]

    try:
        terminal_event(artifacts, "离线阶段：使用空模型缓存启动正式应用并上传公开 WAV 一次。")
        process, log_file = start_app(port, offline_environment, artifacts / "app-phase-1.raw.log")
        processes.append((process, log_file, artifacts / "app-phase-1.raw.log"))
        wait_for_server(process, base_url)

        playwright_manager = sync_playwright()
        playwright = playwright_manager.start()
        executable = Path(playwright.chromium.executable_path)
        if not executable.is_file():
            raise RuntimeError(
                f"未找到已安装的 Playwright Chromium：{executable}。本脚本不会安装浏览器。"
            )
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()
        page.set_default_timeout(30_000)
        expected_netloc = urllib.parse.urlsplit(base_url).netloc

        def check_local_request(route: Route) -> None:
            parsed = urllib.parse.urlsplit(route.request.url)
            is_local = (
                parsed.scheme in {"http", "https"}
                and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
                and parsed.netloc == expected_netloc
            )
            if not is_local:
                message = f"已阻止非本地浏览器请求：{parsed.scheme}://{parsed.netloc}{parsed.path}"
                browser_errors.append(message)
                browser_log.append(message)
                route.abort()
                return
            browser_log.append(f"request {route.request.method} {parsed.path}")
            route.continue_()

        context.route("**/*", check_local_request)

        def record_request(request: object) -> None:
            parsed = urllib.parse.urlsplit(request.url)
            if parsed.path == "/api/transcribe":
                request_id_value = request.headers.get("x-mts-transcription-id", "")
                request_record = {
                    "method": request.method,
                    "request_id": request_id_value,
                    "body_length": len(request.post_data or ""),
                    "filename_present": SOURCE_RECORDING.name in (request.post_data or ""),
                }
                upload_requests.append(request_record)
                browser_log.append(f"upload request id={request_id_value}")
            elif parsed.path == "/api/transcription/retry":
                query_id = urllib.parse.parse_qs(parsed.query).get("id", [""])[0]
                request_record = {
                    "method": request.method,
                    "request_id": query_id,
                    "body_length": len(request.post_data or ""),
                }
                retry_requests.append(request_record)
                browser_log.append(f"retry request id={query_id} body_length={request_record['body_length']}")

        def record_response(response: object) -> None:
            parsed = urllib.parse.urlsplit(response.url)
            browser_log.append(f"response {response.status} {parsed.path}")
            if parsed.path == "/api/transcribe":
                transcribe_responses.append(int(response.status))

        def record_console(message: object) -> None:
            browser_log.append(f"console.{message.type}: {message.text}")
            if message.type == "error" and current_phase[0] != "offline":
                browser_errors.append(f"console.error: {message.text}")

        page.on("request", record_request)
        page.on("response", record_response)
        page.on("console", record_console)
        page.on(
            "pageerror",
            lambda error: (
                browser_log.append(f"pageerror: {error}"),
                browser_errors.append(f"pageerror: {error}"),
            ),
        )

        page.goto(base_url, wait_until="networkidle")
        upload_started = time.monotonic()
        page.locator("#file-input").set_input_files(SOURCE_RECORDING)
        page.wait_for_function(
            "document.querySelector('#transcription-progress').hidden === false", timeout=10_000
        )
        deadline = time.monotonic() + 10
        while not upload_requests and time.monotonic() < deadline:
            page.wait_for_timeout(100)
        if len(upload_requests) != 1:
            raise AssertionError(f"首次操作应发送一次上传请求，实际记录 {len(upload_requests)} 次")
        upload = upload_requests[0]
        request_id = str(upload["request_id"])
        if upload["method"] != "POST" or not re.fullmatch(r"[0-9a-f]{32}", request_id):
            raise AssertionError(f"首次上传请求方法或任务 ID 无效：{upload!r}")
        if not upload["filename_present"]:
            raise AssertionError("首次 multipart 请求没有包含公开 WAV 文件名")

        offline_status = wait_for_terminal_status(
            base_url,
            request_id,
            process,
            OFFLINE_TIMEOUT_SECONDS,
            timeline["offline"],
        )
        response_deadline = time.monotonic() + 5
        while not transcribe_responses and time.monotonic() < response_deadline:
            page.wait_for_timeout(100)
        first_response_code = transcribe_responses[0] if transcribe_responses else -1
        verify_initial_failure(page, offline_status, model_name, offline_cache, first_response_code)
        statuses["offline"] = offline_status
        timings["offline_failure_seconds"] = round(time.monotonic() - upload_started, 3)
        retained_path = data_dir / "transcription-retries" / request_id / "recording.wav"
        if not retained_path.is_file():
            raise AssertionError(f"服务端没有保留原始 WAV：{retained_path}")
        retained_sha_before_restart = sha256_file(retained_path)
        if retained_sha_before_restart != source_sha256:
            raise AssertionError("首次失败后保留的上传音频 SHA-256 与公开 WAV 不一致")
        terminal_event(artifacts, "离线阶段：确认模型准备失败，保留的原始 WAV 与任务 ID 均有效。")
        sanitize_screenshot(page, artifacts, artifacts / "model-preparation-failure.png")

        offline_exit_code = stop_app(process, log_file)
        app_exit_codes.append(offline_exit_code)
        if offline_exit_code != 0:
            raise AssertionError(f"首次应用退出码不是 0：{offline_exit_code}")
        processes.pop()

        current_phase[0] = "retry"
        terminal_event(artifacts, "重试阶段：使用相同数据目录重启应用，并从原页面重试原任务。")
        retry_process, retry_log_file = start_app(
            port, retry_environment, artifacts / "app-phase-2.raw.log"
        )
        processes.append((retry_process, retry_log_file, artifacts / "app-phase-2.raw.log"))
        wait_for_server(retry_process, base_url)
        retained_sha_after_restart = sha256_file(retained_path)
        if retained_sha_after_restart != retained_sha_before_restart:
            raise AssertionError("应用重启后服务端保留的上传音频 SHA-256 发生变化")

        retry_started = time.monotonic()
        page.locator("#retry-upload").click()
        page.wait_for_function(
            "document.querySelector('#retry-upload').hidden === true", timeout=10_000
        )
        deadline = time.monotonic() + 10
        while not retry_requests and time.monotonic() < deadline:
            page.wait_for_timeout(100)
        if len(retry_requests) != 1:
            raise AssertionError(f"原页面应发送一次重试请求，实际记录 {len(retry_requests)} 次")
        retry_request = retry_requests[0]
        if retry_request["method"] != "POST" or retry_request["request_id"] != request_id:
            raise AssertionError(f"重试请求没有复用原任务 ID：{retry_request!r}")
        if retry_request["body_length"] != 0:
            raise AssertionError(f"重试 POST 请求应为空 body：{retry_request!r}")

        retry_status = wait_for_terminal_status(
            base_url,
            request_id,
            retry_process,
            ONLINE_TIMEOUT_SECONDS,
            timeline["retry"],
        )
        statuses["retry"] = retry_status
        retry_upload_count = len(upload_requests)
        if retry_upload_count != 1:
            raise AssertionError(f"重试流程发送了额外上传请求：{upload_requests!r}")
        if retry_status.get("request_id") != request_id:
            raise AssertionError(f"重试状态没有保留原任务 ID：{retry_status!r}")

        if retry_status.get("stage") == "failed" and "模型" in str(retry_status.get("message", "")):
            timings["retry_attempt_seconds"] = round(time.monotonic() - retry_started, 3)
            return {
                "outcome": "unverified",
                "reason": "model preparation failed during retry, so successful inference could not be verified",
                "request_id": request_id,
                "statuses": statuses,
                "timeline": timeline,
                "timings": timings,
                "upload_requests": upload_requests,
                "retry_requests": retry_requests,
                "upload_response_statuses": transcribe_responses,
                "retained_audio_sha256": {
                    "fixture": source_sha256,
                    "before_restart": retained_sha_before_restart,
                    "after_restart": retained_sha_after_restart,
                },
                "model_selection": "validated local model" if local_model_path else "network model",
                "local_model_fallback_reason": local_model_fallback,
                "app_exit_codes": app_exit_codes,
            }
        if retry_status.get("stage") not in {"completed", "complete", "succeeded"}:
            raise AssertionError(f"重试没有成功完成：{retry_status!r}")
        if local_model_path is None and retry_status.get("model") != model_name:
            raise AssertionError(f"重试没有使用 --model 指定的模型：{retry_status!r}")

        page.wait_for_function(
            "document.querySelectorAll('#segment-list .segment').length > 0", timeout=30_000
        )
        page.wait_for_function(
            "document.querySelector('#audio-player').readyState >= 1", timeout=30_000
        )
        transcript_response = page.evaluate(
            """async () => {
              const response = await fetch('/api/transcript');
              return {status: response.status, body: await response.json()};
            }"""
        )
        if transcript_response["status"] != 200:
            raise AssertionError(f"成功重试后的 transcript API 返回 HTTP {transcript_response['status']}")
        segments = assert_segments(transcript_response["body"].get("segments"), duration)
        retry_response = page.evaluate(
            """async () => {
              const response = await fetch('/api/transcript');
              return response.status;
            }"""
        )
        if retry_response != 200:
            raise AssertionError("浏览器页面无法读取成功转写的 transcript")
        search_word = select_search_word(segments)
        search_and_seek = verify_search_and_seek(page, segments, search_word)
        if browser_errors:
            raise AssertionError("检测到浏览器错误：\n" + "\n".join(browser_errors))
        sanitize_screenshot(page, artifacts, artifacts / "retry-transcription-search.png")

        retry_exit_code = stop_app(retry_process, retry_log_file)
        app_exit_codes.append(retry_exit_code)
        if retry_exit_code != 0:
            raise AssertionError(f"重试阶段应用退出码不是 0：{retry_exit_code}")
        processes.pop()
        timings["retry_seconds"] = round(time.monotonic() - retry_started, 3)
        return {
            "outcome": "passed",
            "request_id": request_id,
            "statuses": statuses,
            "timeline": timeline,
            "timings": timings,
            "recognized_segments": segments,
            "search_and_seek": search_and_seek,
            "upload_requests": upload_requests,
            "retry_requests": retry_requests,
            "upload_response_statuses": transcribe_responses,
            "retained_audio_sha256": {
                "fixture": source_sha256,
                "before_restart": retained_sha_before_restart,
                "after_restart": retained_sha_after_restart,
            },
            "model_selection": "validated local model" if local_model_path else "network model",
            "local_model_fallback_reason": local_model_fallback,
            "app_exit_codes": app_exit_codes,
        }
    finally:
        if page is not None:
            try:
                if not (artifacts / "retry-transcription-search.png").exists():
                    sanitize_screenshot(page, artifacts, artifacts / "failure-state.png")
            except (OSError, PlaywrightError):
                pass
        for resource in (context, browser):
            if resource is not None:
                try:
                    resource.close()
                except PlaywrightError:
                    pass
        if playwright_manager is not None and playwright is not None:
            try:
                playwright.stop()
            except PlaywrightError:
                pass
        for process, log_file, _ in reversed(processes):
            try:
                app_exit_codes.append(stop_app(process, log_file))
            except (OSError, subprocess.SubprocessError):
                if not log_file.closed:
                    log_file.close()
        for log_path in (artifacts / "app-phase-1.raw.log", artifacts / "app-phase-2.raw.log"):
            if log_path.exists():
                raw_text = log_path.read_text(encoding="utf-8", errors="replace")
                log_path.with_suffix("").write_text(
                    redact(raw_text, artifacts, (model_path_to_redact,)), encoding="utf-8"
                )
                log_path.unlink()
        (artifacts / "browser.log").write_text(
            redact("\n".join(browser_log) + ("\n" if browser_log else ""), artifacts),
            encoding="utf-8",
        )
        (artifacts / "browser-errors.txt").write_text(
            redact("\n".join(browser_errors) + ("\n" if browser_errors else "none\n"), artifacts),
            encoding="utf-8",
        )
        write_json(artifacts / "status-details.json", statuses, artifacts, (model_path_to_redact,))
        write_json(artifacts / "stage-timeline.json", timeline, artifacts)
        write_json(artifacts / "requests.json", {
            "uploads": upload_requests,
            "retries": retry_requests,
            "upload_response_statuses": transcribe_responses,
        }, artifacts)
        write_json(artifacts / "timings.json", {**timings, "app_exit_codes": app_exit_codes}, artifacts)
        write_json(
            artifacts / "environment.json",
            {
                "model_argument": model_name,
                "retry_model_source": "validated local model" if local_model_path else "network model",
                "local_model_path_configured": bool(os.environ.get(MODEL_PATH_ENV)),
                "local_model_path_validated": local_model_path is not None,
                "local_model_fallback_reason": local_model_fallback,
                "data_dir": str(data_dir),
                "offline_model_cache": str(offline_cache),
                "retry_model_cache": str(retry_cache),
                "browser": "existing Playwright Chromium only",
                "first_phase_offline": True,
                "retry_phase_network_enabled": local_model_path is None,
                "secrets_logged": False,
            },
            artifacts,
            (model_path_to_redact,),
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="重启后使用保留音频重试正式本地转写")
    parser.add_argument("--launch", action="store_true", help="启动正式应用并执行浏览器 smoke")
    parser.add_argument("--model", default="tiny", help="无有效本地模型时联网准备的模型名")
    args = parser.parse_args()
    if not args.launch:
        parser.error("运行浏览器冒烟测试时需要指定 --launch")

    artifacts = artifact_directory()
    terminal_event(artifacts, f"临时证据目录：{artifacts}")
    terminal_event(artifacts, "真实转写重试冒烟开始，在线模型准备最长等待 15 分钟。")
    try:
        result = run_smoke(artifacts, args.model)
        write_json(artifacts / "result.json", result, artifacts)
        outcome = str(result.get("outcome"))
        (artifacts / "smoke-status.txt").write_text(outcome + "\n", encoding="utf-8")
        if outcome == "passed":
            terminal_event(artifacts, "重启后重试、真实转写、搜索和播放器跳转均通过。")
            terminal_event(artifacts, f"证据目录：{artifacts}")
            return 0
        terminal_event(artifacts, "重试模型准备失败，成功推理无法验证。")
        terminal_event(artifacts, f"未验证证据目录：{artifacts}")
        return 2
    except Exception as error:  # noqa: BLE001 - persist evidence for any smoke failure.
        safe_message = redact(f"{type(error).__name__}: {error}", artifacts)
        (artifacts / "failure.txt").write_text(safe_message + "\n", encoding="utf-8")
        (artifacts / "smoke-status.txt").write_text("failed\n", encoding="utf-8")
        terminal_event(artifacts, f"真实转写重试冒烟失败：{safe_message}")
        terminal_event(artifacts, f"失败证据目录：{artifacts}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
