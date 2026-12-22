"""Exercise meeting-transcript quote export in a real browser."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]
QUOTE_TEXT = "下季度需要追加十万元预算。"


def _unused_port() -> int:
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        return int(reservation.getsockname()[1])


def _start_app(port: int, data_dir: Path) -> subprocess.Popen[bytes]:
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
        env={**os.environ, "MTS_DATA_DIR": str(data_dir), "PYTHONUNBUFFERED": "1"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("会议转写工作台未能启动")
        try:
            with urlopen(base_url, timeout=0.5) as response:
                if response.status == 200:
                    return process
        except (OSError, URLError):
            time.sleep(0.05)
    _stop_app(process)
    raise RuntimeError("等待会议转写工作台启动超时")


def _stop_app(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _save_transcript(base_url: str) -> None:
    request = Request(
        f"{base_url}/api/transcript/save",
        data=json.dumps(
            {
                "segments": [
                    {
                        "start": 1.25,
                        "end": 3.0,
                        "text": QUOTE_TEXT,
                        "speaker": "林然",
                    },
                    {
                        "start": 4.0,
                        "end": 5.5,
                        "text": "会议最后确认产品交付日期。",
                        "speaker": "周宁",
                    },
                ],
                "speakers": ["林然", "周宁"],
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        assert response.status == 200


def test_meeting_transcript_quote_search_preview_and_download(tmp_path: Path) -> None:
    require_browser = os.environ.get("MTS_REQUIRE_BROWSER_SMOKE") == "1"
    if require_browser:
        try:
            import playwright.sync_api as playwright
        except ModuleNotFoundError as error:
            pytest.fail(f"缺少 browser-smoke 依赖，无法完成真实浏览器验证：{error}")
    else:
        playwright = pytest.importorskip(
            "playwright.sync_api", reason="安装 browser-smoke 依赖后运行摘录导出浏览器验证"
        )

    data_dir = tmp_path / "meeting-data"
    data_dir.mkdir()
    port = _unused_port()
    base_url = f"http://127.0.0.1:{port}"
    process = _start_app(port, data_dir)

    try:
        with playwright.sync_playwright() as runtime, ExitStack() as cleanup:
            try:
                browser = runtime.chromium.launch(headless=True)
            except playwright.Error as error:
                if require_browser:
                    pytest.fail(f"无法启动 Playwright Chromium，不能跳过真实浏览器验证：{error}")
                pytest.skip(f"未安装 Playwright Chromium：{error}")
            cleanup.callback(browser.close)

            page = browser.new_page(accept_downloads=True)
            page.set_default_timeout(15_000)
            page.goto(base_url, wait_until="networkidle")
            _save_transcript(base_url)
            page.reload(wait_until="networkidle")
            page.locator("#segment-list .segment").first.wait_for(state="visible")

            results = page.locator("#search-results")
            page.locator("#search-input").fill("预算")
            quote_result = results.get_by_text(QUOTE_TEXT)
            quote_result.wait_for(state="visible")
            assert QUOTE_TEXT in results.inner_text()
            assert "产品交付日期" not in results.inner_text()

            selection = results.locator("[data-quote-select]")
            assert selection.count() == 1
            selection.check()
            quote_preview = page.locator("#quote-preview")
            page.wait_for_function(
                """text => {
                  const preview = document.querySelector('#quote-preview');
                  return preview && preview.value.includes(text);
                }""",
                arg=QUOTE_TEXT,
            )
            preview_text = quote_preview.input_value()
            assert "[00:01–00:03]" in preview_text
            assert "林然：" in preview_text
            assert QUOTE_TEXT in preview_text

            with page.expect_download() as download_info:
                page.locator("#quote-download").click()
            download_path = tmp_path / download_info.value.suggested_filename
            download_info.value.save_as(download_path)
            downloaded_text = download_path.read_text(encoding="utf-8")
            assert "[00:01–00:03]" in downloaded_text
            assert "林然：" in downloaded_text
            assert QUOTE_TEXT in downloaded_text
    finally:
        _stop_app(process)
