"""验证 wheel 安装后的仓库外启动、文字保存及跨目录恢复，不运行 ASR。

运行 ``python scripts/smoke_meeting_installed_resume.py``。脚本将 wheel 安装到
``TMPDIR`` 下的隔离环境，使用锁定的 browser-smoke 依赖和已缓存的 Chromium；
不会下载浏览器。命令、退出码、服务和浏览器日志、截图及下载保留在产物目录。
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Page, Route


ROOT = Path(__file__).resolve().parents[1]
POST_INSTALL_FLAG = "--_installed-resume-post-install"
MEETING_ID = "b" * 32
MEETING_NAME = "已安装命令跨目录恢复合成会议"
AUDIO_NAME = f"audio-{'c' * 32}.wav"
AUDIO_DURATION = 8.0
EDITED_TEXT = "已校对：使用同一个绝对数据目录恢复会议。"
SEGMENTS = [
    {"start": 1.25, "end": 3.125, "text": "这段文字将在第一次启动时校对。"},
    {"start": 4.375, "end": 6.75, "text": "第二段保留原始文字和毫秒时间轴。"},
]


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def record_command(
    artifacts: Path,
    name: str,
    command: list[str],
    cwd: Path,
    environment: dict[str, str],
) -> None:
    write_json(
        artifacts / f"{name}-command.json",
        {
            "argv": command,
            "cwd": str(cwd),
            "environment": {
                key: environment[key]
                for key in (
                    "MTS_DATA_DIR",
                    "MTS_MODEL_CACHE",
                    "HF_HUB_OFFLINE",
                    "TRANSFORMERS_OFFLINE",
                    "TMPDIR",
                    "UV_CACHE_DIR",
                    "UV_PROJECT_ENVIRONMENT",
                    "PLAYWRIGHT_BROWSERS_PATH",
                )
                if key in environment
            },
        },
    )


def run_command(
    artifacts: Path,
    name: str,
    command: list[str],
    cwd: Path,
    environment: dict[str, str],
) -> None:
    record_command(artifacts, name, command, cwd, environment)
    exit_code = 127
    with (artifacts / f"{name}.log").open("wb") as command_log:
        try:
            exit_code = subprocess.run(
                command,
                cwd=cwd,
                env=environment,
                stdout=command_log,
                stderr=subprocess.STDOUT,
                check=False,
            ).returncode
        finally:
            (artifacts / f"{name}-exit-code.txt").write_text(f"{exit_code}\n", encoding="utf-8")
    if exit_code != 0:
        raise RuntimeError(f"{name} 失败，退出码 {exit_code}；参见 {name}.log")


def prepare_installation(artifacts: Path, environment: dict[str, str]) -> Path:
    uv = shutil.which("uv", path=environment.get("PATH")) or "uv"
    source = artifacts / "build-source"
    source.mkdir()
    for filename in ("pyproject.toml", "README.md", "uv.lock"):
        shutil.copy2(ROOT / filename, source / filename)
    shutil.copytree(
        ROOT / "meeting_transcript_studio",
        source / "meeting_transcript_studio",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    run_command(
        artifacts,
        "uv-build",
        [uv, "build", "--wheel", "--out-dir", str(artifacts / "dist")],
        source,
        environment,
    )
    wheels = list((artifacts / "dist").glob("*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(f"预期只构建一个 wheel，实际为：{wheels!r}")
    constraints = artifacts / "browser-smoke-constraints.txt"
    run_command(
        artifacts,
        "uv-export",
        [
            uv,
            "export",
            "--locked",
            "--no-dev",
            "--extra",
            "browser-smoke",
            "--no-emit-project",
            "--no-hashes",
            "--output-file",
            str(constraints),
        ],
        source,
        environment,
    )
    venv = artifacts / ".venv"
    run_command(
        artifacts,
        "uv-venv",
        [uv, "venv", "--python", sys.executable, str(venv)],
        artifacts,
        environment,
    )
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run_command(
        artifacts,
        "uv-install",
        [
            uv,
            "pip",
            "install",
            "--python",
            str(python),
            "--constraint",
            str(constraints),
            f"{wheels[0]}[browser-smoke]",
        ],
        artifacts,
        environment,
    )
    return python


def audio_fingerprint(path: Path) -> dict[str, object]:
    metadata = path.stat()
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "size": metadata.st_size,
        "mtime_ns": metadata.st_mtime_ns,
    }


def seed_meeting(artifacts: Path) -> dict[str, object]:
    meeting_dir = artifacts / "meeting-data" / "meetings" / MEETING_ID
    meeting_dir.mkdir(parents=True)
    with wave.open(str(meeting_dir / AUDIO_NAME), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\0\0" * int(AUDIO_DURATION * 16_000))
    record = {
        "segments": SEGMENTS,
        "speakers": [],
        "meeting_name": MEETING_NAME,
        "meeting_date": "2026-12-23",
        "audio_source": AUDIO_NAME,
        "audio_duration": AUDIO_DURATION,
    }
    write_json(meeting_dir / "transcript.json", record)
    write_json(artifacts / "fixture-initial.json", record)
    fingerprint = audio_fingerprint(meeting_dir / AUDIO_NAME)
    write_json(artifacts / "audio-original.json", fingerprint)
    return fingerprint


def verify_saved_record(artifacts: Path, name: str, original_audio: dict[str, object]) -> None:
    data_dir = artifacts / "meeting-data"
    records = sorted(data_dir.rglob("transcript.json"))
    expected_path = data_dir / "meetings" / MEETING_ID / "transcript.json"
    if records != [expected_path]:
        raise AssertionError(f"会议库出现空记录、重复会议或意外记录：{records!r}")
    record = json.loads(expected_path.read_text(encoding="utf-8"))
    write_json(artifacts / f"{name}-record.json", record)
    expected_segments = [dict(segment) for segment in SEGMENTS]
    expected_segments[0]["text"] = EDITED_TEXT
    if record.get("segments") != expected_segments:
        raise AssertionError(f"已保存正文或原始时间轴不符：{record.get('segments')!r}")
    if record.get("meeting_name") != MEETING_NAME:
        raise AssertionError("保存或恢复后会议名称发生变化")
    if record.get("audio_source") != AUDIO_NAME or record.get("audio_duration") != AUDIO_DURATION:
        raise AssertionError("保存或恢复后源音频映射或时长发生变化")
    fingerprint = audio_fingerprint(expected_path.parent / AUDIO_NAME)
    write_json(artifacts / f"{name}-audio.json", fingerprint)
    if fingerprint != original_audio:
        raise AssertionError("仅编辑和回放文字稿却改写了源音频")


def unused_port() -> int:
    for _attempt in range(100):
        port = random.randint(20_000, 49_000)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            try:
                listener.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("没有可用于冒烟服务的本地端口")


def wait_for_server(process: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"已安装 CLI 在服务就绪前退出：{process.returncode}")
        try:
            with urllib.request.urlopen(base_url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待已安装 CLI 的 HTTP 服务超时")


def verify_page(page: Page, edited: bool) -> None:
    expected_text = [EDITED_TEXT if edited else SEGMENTS[0]["text"], SEGMENTS[1]["text"]]
    page.wait_for_function(
        """expected => {
          const rows = [...document.querySelectorAll('#segment-list .segment')];
          return rows.length === expected.length && rows.every((row, index) =>
            row.querySelector('.segment-text')?.textContent === expected[index]);
        }""",
        arg=expected_text,
    )
    timestamps = page.locator("#segment-list .segment-time").all_text_contents()
    if timestamps != ["00:01", "00:04"]:
        raise AssertionError(f"恢复后的页面时间戳不符：{timestamps!r}")
    page.wait_for_function(
        "expected => document.querySelector('#minutes-name')?.value === expected",
        arg=MEETING_NAME,
    )


def verify_audio(page: Page, artifacts: Path, name: str, base_url: str) -> None:
    response = page.request.get(f"{base_url}/api/audio?meeting={MEETING_ID}")
    body = response.body()
    (artifacts / f"{name}-audio.wav").write_bytes(body)
    if response.status != 200 or not response.headers.get("content-type", "").startswith("audio/"):
        raise AssertionError(f"音频端点无效：HTTP {response.status}，{response.headers!r}")
    expected_audio = artifacts / "meeting-data" / "meetings" / MEETING_ID / AUDIO_NAME
    if body != expected_audio.read_bytes():
        raise AssertionError("/api/audio 未返回相同的预置源录音")
    with wave.open(io.BytesIO(body), "rb") as audio:
        if audio.getnframes() / audio.getframerate() != AUDIO_DURATION:
            raise AssertionError("/api/audio 未返回有效且时长正确的 WAV")
    page.wait_for_function(
        """duration => {
          const player = document.querySelector('#audio-player');
          return player.readyState >= 2 && player.duration === duration;
        }""",
        arg=AUDIO_DURATION,
    )
    page.locator('.segment[data-index="0"] .segment-time').click()
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return !player.paused && player.currentTime > 1.45 && player.error === null;
        }""",
    )
    player_state = page.locator("#audio-player").evaluate(
        """player => {
          player.pause();
          return {src: player.currentSrc, duration: player.duration,
            currentTime: player.currentTime, readyState: player.readyState};
        }"""
    )
    write_json(artifacts / f"{name}-player.json", player_state)
    if urlsplit(player_state["src"]).path != "/api/audio":
        raise AssertionError(f"播放器未使用已安装应用的音频接口：{player_state!r}")


def verify_subtitles(page: Page, artifacts: Path) -> None:
    for format_name, separator in (("srt", ","), ("vtt", ".")):
        with page.expect_download() as download_event:
            page.locator(f"#export-{format_name}").click()
        download = download_event.value
        destination = artifacts / f"resumed-transcript.{format_name}"
        download.save_as(destination)
        actual = destination.read_text(encoding="utf-8").replace("\r\n", "\n")
        cues = [
            f"00:00:01{separator}250 --> 00:00:03{separator}125\n{EDITED_TEXT}",
            f"00:00:04{separator}375 --> 00:00:06{separator}750\n{SEGMENTS[1]['text']}",
        ]
        if format_name == "srt":
            expected = f"1\n{cues[0]}\n\n2\n{cues[1]}\n"
        else:
            expected = "WEBVTT\n\n" + "\n\n".join(cues) + "\n"
        if actual != expected:
            raise AssertionError(f"{format_name.upper()} 的校对正文、顺序或时间轴不符：{actual!r}")


def run_phase(
    browser: Browser,
    artifacts: Path,
    entry_point: Path,
    environment: dict[str, str],
    resumed: bool,
) -> None:
    name = "resumed" if resumed else "first-start"
    cwd = artifacts / name
    cwd.mkdir()
    if cwd.resolve().is_relative_to(ROOT):
        raise AssertionError(f"启动目录必须在仓库外：{cwd}")
    base_url = f"http://127.0.0.1:{unused_port()}"
    command = [str(entry_point), "--host", "127.0.0.1", "--port", str(urlsplit(base_url).port)]
    record_command(artifacts, name, command, cwd, environment)
    browser_log: list[str] = []
    browser_errors: list[str] = []
    process = None
    context = None
    page = None
    exit_code = "not-started"
    with (artifacts / f"{name}-server.log").open("wb") as server_log:
        try:
            process = subprocess.Popen(
                command, cwd=cwd, env=environment, stdout=server_log, stderr=subprocess.STDOUT
            )
            wait_for_server(process, base_url)
            context = browser.new_context(accept_downloads=True)
            context.tracing.start(screenshots=True, snapshots=True)

            def guard_request(route: Route) -> None:
                request = route.request
                parsed = urlsplit(request.url)
                browser_log.append(f"request {request.method} {request.url}")
                if parsed.netloc != urlsplit(base_url).netloc or parsed.scheme != "http":
                    browser_errors.append(f"已阻止非本地请求：{request.url}")
                    route.abort()
                elif parsed.path in {"/api/transcribe", "/api/transcription/retry"}:
                    browser_errors.append(f"预置会议不应触发 ASR：{request.url}")
                    route.abort()
                else:
                    route.continue_()

            context.route("**/*", guard_request)
            page = context.new_page()
            page.set_default_timeout(30_000)

            def record_console(message: object) -> None:
                browser_log.append(f"console.{message.type} {message.text}")
                if message.type == "error":
                    browser_errors.append(f"console.error {message.text}")

            def record_page_error(error: object) -> None:
                browser_errors.append(f"pageerror {error}")

            def record_response(response: object) -> None:
                browser_log.append(f"response {response.status} {response.url}")
                if response.status >= 400:
                    browser_errors.append(f"HTTP {response.status} {response.url}")

            page.on("console", record_console)
            page.on("pageerror", record_page_error)
            page.on("response", record_response)
            page.goto(f"{base_url}/?meeting={MEETING_ID}", wait_until="networkidle")
            verify_page(page, edited=resumed)
            response = page.request.get(f"{base_url}/api/meetings")
            meetings = response.json()
            write_json(artifacts / f"{name}-meetings.json", meetings)
            if response.status != 200 or meetings.get("meetings") != [
                {
                    "id": MEETING_ID,
                    "meeting_name": MEETING_NAME,
                    "meeting_date": "2026-12-23",
                    "speakers": [],
                }
            ]:
                raise AssertionError(f"应仅恢复一场原会议，不能新增空会议：{meetings!r}")
            if not resumed:
                row = page.locator('.segment[data-index="0"]')
                row.locator('[data-action="edit"]').click()
                row.locator(".segment-editor").fill(EDITED_TEXT)
                with page.expect_response(
                    lambda result: urlsplit(result.url).path == "/api/transcript/save"
                    and result.request.method == "POST"
                ) as saved_event:
                    row.locator('[data-action="save-text"]').click()
                saved = saved_event.value
                write_json(artifacts / "first-start-save-response.json", saved.json())
                if saved.status != 200:
                    raise AssertionError(f"校对保存失败：HTTP {saved.status}")
                verify_page(page, edited=True)
            transcript = page.request.get(f"{base_url}/api/transcript?meeting={MEETING_ID}")
            write_json(artifacts / f"{name}-transcript-api.json", transcript.json())
            expected_segments = [dict(segment) for segment in SEGMENTS]
            expected_segments[0]["text"] = EDITED_TEXT
            if transcript.status != 200 or transcript.json().get("segments") != expected_segments:
                raise AssertionError("保存或恢复后 API 正文及精确时间轴不符")
            verify_audio(page, artifacts, name, base_url)
            if resumed:
                verify_subtitles(page, artifacts)
            if browser_errors:
                raise AssertionError("浏览器检查失败：\n" + "\n".join(browser_errors))
        finally:
            try:
                if page is not None:
                    page.screenshot(path=str(artifacts / f"{name}.png"), full_page=True)
                    (artifacts / f"{name}-page.html").write_text(
                        page.content(), encoding="utf-8"
                    )
                if context is not None:
                    try:
                        context.tracing.stop(path=str(artifacts / f"{name}-trace.zip"))
                    finally:
                        context.close()
            finally:
                if process is not None:
                    if process.poll() is None:
                        process.send_signal(signal.SIGINT)
                        try:
                            process.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)
                    exit_code = str(process.returncode)
                (artifacts / f"{name}-exit-code.txt").write_text(exit_code + "\n", encoding="utf-8")
                (artifacts / f"{name}-browser.log").write_text(
                    "\n".join(browser_log) + "\n", encoding="utf-8"
                )
                (artifacts / f"{name}-browser-errors.txt").write_text(
                    "\n".join(browser_errors) + ("\n" if browser_errors else "none\n"),
                    encoding="utf-8",
                )
    if exit_code != "0":
        raise AssertionError(f"{name} 的已安装 CLI 未正常退出：{exit_code}")
    if (cwd / ".meeting-transcript-studio").exists():
        raise AssertionError(f"{name} 未使用指定的绝对 MTS_DATA_DIR")


def run_browser_check(artifacts: Path) -> None:
    from playwright.sync_api import sync_playwright

    import meeting_transcript_studio

    installed = Path(meeting_transcript_studio.__file__).resolve()
    venv = artifacts / ".venv"
    if not installed.is_relative_to(venv) or installed.is_relative_to(ROOT):
        raise AssertionError(f"未从隔离环境加载已安装 wheel：{installed}")
    entry_point = venv / (
        "Scripts/meeting-transcript-studio.exe"
        if os.name == "nt"
        else "bin/meeting-transcript-studio"
    )
    if not entry_point.is_file():
        raise FileNotFoundError(f"wheel 没有安装 CLI entry point：{entry_point}")
    write_json(
        artifacts / "installed-package.json",
        {"module": str(installed), "python": sys.executable, "entry_point": str(entry_point)},
    )
    environment = os.environ.copy()
    environment["MTS_DATA_DIR"] = str((artifacts / "meeting-data").resolve())
    environment["MTS_MODEL_CACHE"] = str(artifacts / "models")
    environment["HF_HUB_OFFLINE"] = "1"
    environment["TRANSFORMERS_OFFLINE"] = "1"
    environment["PYTHONUNBUFFERED"] = "1"
    original_audio = seed_meeting(artifacts)
    with sync_playwright() as playwright:
        executable = Path(playwright.chromium.executable_path)
        if not executable.is_file():
            raise RuntimeError(
                f"未找到已缓存的 Playwright Chromium：{executable}。本脚本不会下载浏览器。"
            )
        write_json(artifacts / "browser.json", {"executable": str(executable)})
        browser = playwright.chromium.launch(headless=True)
        try:
            run_phase(browser, artifacts, entry_point, environment, resumed=False)
            verify_saved_record(artifacts, "after-first-stop", original_audio)
            run_phase(browser, artifacts, entry_point, environment, resumed=True)
            verify_saved_record(artifacts, "after-resumed-stop", original_audio)
        finally:
            browser.close()
    model_cache = artifacts / "models"
    if model_cache.exists() and any(model_cache.iterdir()):
        raise AssertionError("恢复合成会议期间意外创建了 ASR 模型缓存")


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == POST_INSTALL_FLAG:
        artifacts = Path(sys.argv[2]).resolve()

        def action() -> None:
            run_browser_check(artifacts)
    elif len(sys.argv) == 1:
        parent = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
        parent.mkdir(parents=True, exist_ok=True)
        artifacts = Path(tempfile.mkdtemp(prefix="meeting-installed-resume-smoke-", dir=parent))
        print(f"安装后恢复冒烟产物目录：{artifacts}", flush=True)

        def action() -> None:
            if artifacts.is_relative_to(ROOT):
                raise RuntimeError("TMPDIR 必须位于仓库外，以验证仓库外启动")
            environment = os.environ.copy()
            for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "MTS_DATA_DIR"):
                environment.pop(key, None)
            for key in ("TMPDIR", "TMP", "TEMP"):
                environment[key] = str(artifacts)
            environment["UV_PROJECT_ENVIRONMENT"] = str(artifacts / ".venv")
            environment["UV_CACHE_DIR"] = str(artifacts / "uv-cache")
            environment["PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD"] = "1"
            python = prepare_installation(artifacts, environment)
            run_command(
                artifacts,
                "browser-check",
                [
                    str(python),
                    "-I",
                    str(Path(__file__).resolve()),
                    POST_INSTALL_FLAG,
                    str(artifacts),
                ],
                artifacts,
                environment,
            )
    else:
        print(f"用法：python {Path(__file__).name}", file=sys.stderr)
        return 2
    try:
        action()
    finally:
        exception_info = sys.exc_info()
        if exception_info[0] is not None:
            failure = "".join(traceback.format_exception(*exception_info))
            with (artifacts / "failure.txt").open("a", encoding="utf-8") as failure_log:
                failure_log.write(failure)
            (artifacts / "smoke-status.txt").write_text("failed\n", encoding="utf-8")
            print(f"安装后恢复冒烟失败，详见 {artifacts / 'failure.txt'}", file=sys.stderr)
    (artifacts / "smoke-status.txt").write_text("passed\n", encoding="utf-8")
    print(f"安装后恢复冒烟通过。产物目录：{artifacts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
