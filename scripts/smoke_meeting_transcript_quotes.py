"""用真实 Chromium 验证搜索命中定位、引用预览和 TXT 下载。

运行前安装 browser-smoke 依赖，并将 Playwright 指向已安装的 Chromium：
    export TMPDIR="${TMPDIR:-/tmp}"
    export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
    uv sync --locked --extra browser-smoke
    uv run --locked python scripts/smoke_meeting_transcript_quotes.py

转写数据、服务日志和实际下载内容仅保存在 TMPDIR 下的临时目录中。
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
from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "transcript_quotes" / "transcript.json"
SAMPLE = json.loads(EXAMPLE.read_text(encoding="utf-8"))
SEGMENTS = SAMPLE["segments"]
SEARCH_QUERY = "星桥"
QUOTE_TEXT = SEGMENTS[0]["text"]
EXPECTED_QUOTE = f"[00:04–00:07] 林岚：{QUOTE_TEXT}"


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(
    port: int, environment: dict[str, str], log_path: Path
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


def wait_for_server(process: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"网页服务意外退出，服务日志：\n{log}")
        try:
            with urllib.request.urlopen(base_url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时。")


def save_sample_transcript(base_url: str) -> None:
    payload = {"segments": SEGMENTS, "speakers": SAMPLE["speakers"]}
    request = urllib.request.Request(
        f"{base_url}/api/transcript/save",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"保存合成转写失败：HTTP {response.status}")


def check_browser_errors(errors: list[str]) -> None:
    if errors:
        raise AssertionError("浏览器运行期间出现错误：\n" + "\n".join(errors))


def run() -> Path:
    tmpdir_value = os.environ.get("TMPDIR")
    if not tmpdir_value:
        raise RuntimeError("请先将 TMPDIR 设置为临时工作目录。")
    tmpdir = Path(tmpdir_value).resolve()
    tmpdir.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke`；"
            "本脚本不会自动安装 Playwright 或浏览器。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-transcript-quotes-smoke-", dir=tmpdir) as temporary:
        temporary_path = Path(temporary)
        data_dir = temporary_path / "meeting-data"
        data_dir.mkdir()
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["PYTHONUNBUFFERED"] = "1"
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temporary_path / "server.log"
        process, log_file = start_app(port, environment, log_path)

        try:
            wait_for_server(process, base_url, log_path)
            save_sample_transcript(base_url)
            browser_errors: list[str] = []

            with sync_playwright() as playwright:
                browser_executable = Path(playwright.chromium.executable_path)
                if not browser_executable.is_file():
                    raise RuntimeError(
                        "找不到已安装的 Playwright Chromium："
                        f"{browser_executable}。请将 PLAYWRIGHT_BROWSERS_PATH 指向已有浏览器缓存；"
                        "本脚本不会安装 Chromium。"
                    )
                try:
                    browser = playwright.chromium.launch(headless=True)
                except Exception as error:
                    raise RuntimeError(
                        "无法启动已安装的 Playwright Chromium；请检查浏览器缓存和系统依赖。"
                        "本脚本不会安装 Chromium。"
                    ) from error

                try:
                    page: Page = browser.new_page(accept_downloads=True)
                    page.set_default_timeout(30_000)
                    page.on(
                        "console",
                        lambda message: browser_errors.append(f"console.error: {message.text}")
                        if message.type == "error"
                        else None,
                    )
                    page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
                    page.on(
                        "response",
                        lambda response: browser_errors.append(
                            f"HTTP {response.status}: {response.url}"
                        )
                        if response.status >= 500
                        else None,
                    )
                    page.goto(base_url, wait_until="networkidle")
                    check_browser_errors(browser_errors)
                    page.wait_for_function(
                        "document.querySelectorAll('#segment-list .segment').length === 2"
                    )

                    page.locator("#search-input").fill(SEARCH_QUERY)
                    page.wait_for_function(
                        "document.querySelector('#search-count').textContent.trim() === '1 处'"
                    )
                    results = page.locator("#search-results")
                    result_buttons = results.locator("button[data-result-index]")
                    assert result_buttons.count() == 1, "星桥搜索应只命中一条转写片段。"
                    assert QUOTE_TEXT in results.inner_text()
                    assert "评审清单" not in results.inner_text()

                    result_buttons.first.click()
                    page.wait_for_function(
                        "document.querySelector('#segment-list .segment[data-index=\"0\"]')"
                        ".classList.contains('is-targeted')"
                    )

                    selection = results.locator('[data-quote-select="0"]')
                    assert selection.count() == 1, "搜索命中缺少引用选择框。"
                    selection.check()
                    preview = page.locator("#quote-preview")
                    page.wait_for_function(
                        "expected => document.querySelector('#quote-preview').value === expected",
                        arg=EXPECTED_QUOTE,
                    )
                    assert preview.input_value() == EXPECTED_QUOTE

                    download_path = temporary_path / "实际下载的会议引用.txt"
                    with page.expect_download() as download_event:
                        page.locator("#quote-download").click()
                    download_event.value.save_as(download_path)
                    downloaded_text = download_path.read_text(encoding="utf-8")
                    assert downloaded_text == EXPECTED_QUOTE, (
                        f"实际下载的引用内容不符：{downloaded_text!r} != {EXPECTED_QUOTE!r}"
                    )
                    check_browser_errors(browser_errors)
                finally:
                    browser.close()
        finally:
            stop_app(process, log_file)

    print("真实 Chromium 引用导出冒烟通过：搜索定位、预览和 TXT 下载均已验证。")
    return tmpdir


if __name__ == "__main__":
    run()
