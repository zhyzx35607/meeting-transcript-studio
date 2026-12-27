"""使用已缓存的本地 Chromium 端到端验证首次体验演示。

运行 ``python scripts/smoke_meeting_first_run.py``。脚本先将锁定的浏览器冒烟测试依赖
同步到 ``TMPDIR`` 下的隔离环境，再在该环境中重新运行；不会安装浏览器。日志和截图
等产物保留在 ``TMPDIR`` 下。
"""

from __future__ import annotations

import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import wave
from http.cookiejar import CookieJar
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from playwright.sync_api import Page, Route


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "scripts" / "demo_meeting.py"
POST_SYNC_FLAG = "--_first-run-smoke-post-sync"
QUERY = "发布计划"
EXPECTED_SEGMENT_INDEX = 1
EXPECTED_START = 3.774125


def unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_server(process: subprocess.Popen[bytes], url: str) -> None:
    deadline = time.monotonic() + 45
    last_error = ""
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("演示程序在 HTTP 服务就绪前退出")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError) as error:
            last_error = str(error)
            time.sleep(0.2)
    raise RuntimeError(f"等待演示 HTTP 服务超时：{last_error}")


def verify_audio_endpoint(base_url: str) -> None:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    with opener.open(f"{base_url}/api/meetings", timeout=15) as response:
        meetings = json.load(response).get("meetings")
    if not isinstance(meetings, list) or len(meetings) != 1:
        raise AssertionError(f"预期恰好一个演示会议，实际会议列表为：{meetings!r}")

    meeting_id = meetings[0].get("id")
    if not isinstance(meeting_id, str) or not meeting_id:
        raise AssertionError(f"演示会议缺少有效 ID：{meetings[0]!r}")
    selection = urllib.request.Request(
        f"{base_url}/api/meetings/select",
        data=json.dumps({"meeting_id": meeting_id}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener.open(selection, timeout=15) as response:
        if response.status != 200:
            raise AssertionError(f"选择演示会议返回 HTTP {response.status}")

    with opener.open(f"{base_url}/api/audio", timeout=15) as response:
        if response.status != 200:
            raise AssertionError(f"/api/audio 返回 HTTP {response.status}")
        content_type = response.headers.get_content_type()
        data = response.read()

    if not content_type.startswith("audio/"):
        raise AssertionError(f"/api/audio 返回了意外的内容类型：{content_type!r}")
    if not data:
        raise AssertionError("/api/audio 返回内容为空")
    try:
        with wave.open(io.BytesIO(data), "rb") as audio:
            if audio.getnframes() <= 0 or audio.getframerate() <= 0:
                raise AssertionError("/api/audio WAV 没有可播放的音频帧")
    except (wave.Error, EOFError) as error:
        raise AssertionError("/api/audio 未返回可解码的 WAV 文件") from error


def verify_search_seek_and_play(page: Page) -> None:
    page.locator("#meeting-search-query").fill(QUERY)
    page.wait_for_function(
        "document.querySelector('#meeting-search-count').textContent.trim() === '1 处'",
        timeout=15_000,
    )
    results = page.locator("#meeting-search-results .meeting-search-result[data-result-index]")
    if results.count() != 1:
        raise AssertionError(f"预期找到一个“{QUERY}”跨会议搜索结果，实际为 {results.count()} 个")
    result_text = results.first.inner_text()
    if "预置样例" not in result_text or QUERY not in result_text:
        raise AssertionError(f"搜索结果没有显示预置样例标识和命中关键词：{result_text!r}")

    page.evaluate(
        """() => {
          const player = document.querySelector('#audio-player');
          window.__firstRunSeeked = null;
          player.addEventListener(
            'seeked',
            () => { window.__firstRunSeeked = player.currentTime; },
            {once: true},
          );
        }"""
    )
    results.first.click()
    page.wait_for_function("window.__firstRunSeeked !== null", timeout=15_000)
    page.wait_for_function(
        "document.querySelectorAll('#segment-list .segment').length >= 2",
        timeout=15_000,
    )
    page.wait_for_function(
        """() => document.querySelector('.segment[data-index="1"]')
          ?.classList.contains('is-targeted') === true""",
        timeout=10_000,
    )
    actual_time = float(page.evaluate("window.__firstRunSeeked"))
    if abs(actual_time - EXPECTED_START) > 0.05:
        raise AssertionError(f"搜索结果定位到 {actual_time} 秒，预期为 {EXPECTED_START} 秒")

    page.wait_for_function(
        """target => {
          const player = document.querySelector('#audio-player');
          return !player.paused && player.currentTime > target + 0.2;
        }""",
        arg=EXPECTED_START,
        timeout=10_000,
    )
    player_state = page.locator("#audio-player").evaluate(
        "player => ({duration: player.duration, src: player.currentSrc})"
    )
    if urlsplit(player_state["src"]).path != "/api/audio":
        raise AssertionError(f"浏览器播放器未使用 /api/audio：{player_state['src']!r}")
    if player_state["duration"] <= EXPECTED_START:
        raise AssertionError(f"音频时长不足以定位搜索结果：{player_state['duration']}")


def run_browser_check(artifacts: Path) -> None:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "已同步 browser-smoke 依赖，但 Playwright 仍不可用"
        ) from error

    browser_log: list[str] = []
    browser_errors: list[str] = []
    process: subprocess.Popen[bytes] | None = None
    browser = None
    context = None
    page = None
    app_log = (artifacts / "demo-process.log").open("wb")
    app_exit_code = "not-started"
    completed = False
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"

    try:
        if not DEMO.is_file():
            raise FileNotFoundError(f"找不到首次体验演示入口：{DEMO}")

        environment = os.environ.copy()
        environment.pop("MTS_DATA_DIR", None)
        environment["TMPDIR"] = str(artifacts)
        environment["TMP"] = str(artifacts)
        environment["TEMP"] = str(artifacts)
        environment["MTS_MODEL_CACHE"] = str(artifacts / "models")
        environment["HF_HUB_OFFLINE"] = "1"
        environment["TRANSFORMERS_OFFLINE"] = "1"
        process = subprocess.Popen(
            [sys.executable, str(DEMO), "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            env=environment,
            stdout=app_log,
            stderr=subprocess.STDOUT,
        )
        wait_for_server(process, base_url)
        verify_audio_endpoint(base_url)

        with sync_playwright() as playwright:
            try:
                executable = Path(playwright.chromium.executable_path)
                if not executable.is_file():
                    raise RuntimeError(
                        f"未找到已缓存的 Playwright Chromium：{executable}。"
                        "请另行安装或缓存 Chromium；本冒烟测试不会安装浏览器。"
                    )
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context()
                page = context.new_page()
                page.set_default_timeout(30_000)

                expected_origin = urlsplit(base_url).netloc

                def check_local_request(route: Route) -> None:
                    request_url = route.request.url
                    parsed = urlsplit(request_url)
                    is_local = (
                        parsed.scheme in {"http", "https"}
                        and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
                        and parsed.netloc == expected_origin
                    )
                    if not is_local:
                        message = f"已阻止非本地请求：{request_url}"
                        browser_errors.append(message)
                        browser_log.append(message)
                        route.abort()
                        return
                    browser_log.append(f"request {route.request.method} {request_url}")
                    route.continue_()

                context.route("**/*", check_local_request)
                page.on(
                    "console",
                    lambda message: (
                        browser_log.append(f"console.{message.type}：{message.text}"),
                        browser_errors.append(f"console.error: {message.text}")
                        if message.type == "error"
                        else None,
                    ),
                )
                page.on(
                    "pageerror",
                    lambda error: (
                        browser_log.append(f"页面错误：{error}"),
                        browser_errors.append(f"页面错误：{error}"),
                    ),
                )

                def record_response(response: object) -> None:
                    url = response.url
                    status = response.status
                    browser_log.append(f"响应 {status} {url}")
                    if status >= 500:
                        browser_errors.append(f"HTTP {status}：{url}")

                page.on("response", record_response)
                page.goto(base_url, wait_until="networkidle")
                verify_search_seek_and_play(page)
                if browser_errors:
                    raise AssertionError("browser errors detected:\n" + "\n".join(browser_errors))
                completed = True
            finally:
                if page is not None:
                    try:
                        page.screenshot(path=str(artifacts / "first-run.png"), full_page=True)
                    except (OSError, PlaywrightError) as error:
                        browser_log.append(f"截图失败：{error}")
                if context is not None:
                    context.close()
                if browser is not None:
                    browser.close()
    finally:
        if process is not None:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            app_exit_code = str(process.returncode)
            if process.returncode != 0:
                browser_errors.append(f"正式应用未正常退出，退出码：{process.returncode}")
                completed = False
            remaining_sample_dirs = list(artifacts.glob("meeting-first-run-*"))
            if remaining_sample_dirs:
                browser_errors.append(
                    "正式应用退出后仍残留临时样例目录："
                    + ", ".join(path.name for path in remaining_sample_dirs)
                )
                completed = False
        model_cache = artifacts / "models"
        if model_cache.exists() and any(model_cache.iterdir()):
            browser_errors.append("首次体验期间意外创建了模型缓存内容")
            completed = False
        app_log.close()
        (artifacts / "demo-exit-code.txt").write_text(app_exit_code + "\n", encoding="utf-8")
        (artifacts / "browser.log").write_text(
            "\n".join(browser_log) + ("\n" if browser_log else ""), encoding="utf-8"
        )
        (artifacts / "browser-errors.txt").write_text(
            "\n".join(browser_errors) + ("\n" if browser_errors else "none\n"),
            encoding="utf-8",
        )
        (artifacts / "smoke-status.txt").write_text(
            "passed\n" if completed else "failed\n", encoding="utf-8"
        )


def artifact_directory() -> Path:
    parent = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser()
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="meeting-first-run-smoke-", dir=parent))


def sync_dependencies_and_reexec() -> int:
    artifacts = artifact_directory()
    project_environment = artifacts / ".venv"
    uv_cache = artifacts / "uv-cache"
    sync_environment = os.environ.copy()
    sync_environment["TMPDIR"] = str(artifacts)
    sync_environment["TMP"] = str(artifacts)
    sync_environment["TEMP"] = str(artifacts)
    sync_environment["UV_PROJECT_ENVIRONMENT"] = str(project_environment)
    sync_environment["UV_CACHE_DIR"] = str(uv_cache)

    sync_log_path = artifacts / "uv-sync.log"
    with sync_log_path.open("wb") as sync_log:
        uv = shutil.which("uv", path=sync_environment.get("PATH"))
        if uv is None:
            sync_log.write("PATH 中找不到 uv 可执行文件\n".encode())
            sync_code = 127
        else:
            sync_code = subprocess.run(
                [uv, "sync", "--locked", "--extra", "browser-smoke"],
                cwd=ROOT,
                env=sync_environment,
                stdout=sync_log,
                stderr=subprocess.STDOUT,
                check=False,
            ).returncode
    (artifacts / "uv-sync-exit-code.txt").write_text(f"{sync_code}\n", encoding="utf-8")
    if sync_code != 0:
        (artifacts / "smoke-status.txt").write_text("依赖同步失败\n", encoding="utf-8")
        print(f"依赖同步失败；日志目录：{artifacts}", file=sys.stderr)
        return sync_code

    python = project_environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        (artifacts / "smoke-status.txt").write_text(
            "隔离环境中的 Python 不存在\n", encoding="utf-8"
        )
        print(f"隔离环境中的 Python 不存在；日志目录：{artifacts}", file=sys.stderr)
        return 1

    sync_environment["FIRST_RUN_SMOKE_ARTIFACTS"] = str(artifacts)
    sync_environment["UV_PROJECT_ENVIRONMENT"] = str(project_environment)
    sync_environment["UV_CACHE_DIR"] = str(uv_cache)
    os.execve(
        str(python),
        [str(python), str(Path(__file__).resolve()), POST_SYNC_FLAG],
        sync_environment,
    )
    return 1


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == POST_SYNC_FLAG:
        artifact_value = os.environ.get("FIRST_RUN_SMOKE_ARTIFACTS")
        if not artifact_value:
            print("缺少首次体验冒烟测试产物目录", file=sys.stderr)
            return 2
        artifacts = Path(artifact_value)
        try:
            from playwright.sync_api import Error as PlaywrightError
        except ImportError as error:
            (artifacts / "failure.txt").write_text(
                f"{type(error).__name__}：{error}\n", encoding="utf-8"
            )
            (artifacts / "smoke-status.txt").write_text("失败\n", encoding="utf-8")
            print(f"首次体验冒烟测试失败：{error}\n产物目录：{artifacts}", file=sys.stderr)
            return 1
        try:
            run_browser_check(artifacts)
        except (
            AssertionError,
            OSError,
            PlaywrightError,
            RuntimeError,
            subprocess.SubprocessError,
            urllib.error.URLError,
            ValueError,
            wave.Error,
        ) as error:
            (artifacts / "failure.txt").write_text(
                f"{type(error).__name__}：{error}\n", encoding="utf-8"
            )
            (artifacts / "smoke-status.txt").write_text("失败\n", encoding="utf-8")
            print(f"首次体验冒烟测试失败：{error}\n产物目录：{artifacts}", file=sys.stderr)
            return 1
        print(f"首次体验冒烟测试通过。产物目录：{artifacts}")
        return 0
    return sync_dependencies_and_reexec()


if __name__ == "__main__":
    raise SystemExit(main())
