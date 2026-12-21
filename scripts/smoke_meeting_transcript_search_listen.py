"""用真实浏览器验证当前会议搜索、定位回听及筛选导出。

运行前安装项目的 browser-smoke 依赖，并将 Playwright 指向已有 Chromium 缓存：
    export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv sync --extra browser-smoke
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv run python scripts/smoke_meeting_transcript_search_listen.py

该脚本只导入本地字幕和 WAV fixture，不运行 ASR，也不会安装 Chromium。运行产物会保留在
系统临时目录（或 TMPDIR）下的独立 artifacts 目录中。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import (
    SMOKE_AUDIO,
    SMOKE_QUERY,
    SMOKE_SPEAKER,
    SMOKE_SUBTITLES,
    seed_fixture_transcript,
    start_app,
    stop_app,
    unused_port,
    wait_for_server,
)

NO_MATCH_QUERY = "不存在的搜索词"

if TYPE_CHECKING:
    from playwright.sync_api import Page


def save_screenshot(page: Page, path: Path) -> None:
    page.screenshot(path=str(path), full_page=True)


def seek_and_listen(page: Page, result_index: int, expected: dict[str, object]) -> None:
    player = page.locator("#audio-player")
    expected_start = float(expected["start"])
    offset = player.evaluate(
        """(player, target) => {
          player.pause();
          const midpoint = player.duration * 0.5;
          const alternate = player.duration * 0.8;
          const offset = Math.abs(midpoint - target) > 0.1 ? midpoint : alternate;
          player.currentTime = offset;
          return offset;
        }""",
        expected_start,
    )
    page.wait_for_function(
        "offset => Math.abs(document.querySelector('#audio-player').currentTime - offset) < 0.05",
        arg=offset,
    )
    player.evaluate(
        """player => {
          window.__meetingSearchSeeked = false;
          player.addEventListener('seeked', () => {
            window.__meetingSearchSeeked = true;
          }, { once: true });
        }"""
    )
    page.locator("#search-results button[data-result-index]").nth(result_index).click()
    page.wait_for_function("window.__meetingSearchSeeked", timeout=10_000)
    actual_start = float(player.evaluate("player => player.currentTime"))
    assert abs(actual_start - expected_start) <= 0.05, (
        f"点击第 {result_index + 1} 个搜索命中后定位错误："
        f"{actual_start} != {expected_start}"
    )
    assert player.evaluate("player => player.paused"), "点击搜索命中后播放器应保持暂停"
    assert page.locator(f'.segment[data-index="{int(expected["segment_index"])}"]').evaluate(
        "row => row.classList.contains('is-targeted')"
    ), "点击搜索命中后没有聚焦到对应转写片段"

    player.evaluate("player => player.play()")
    page.wait_for_function(
        """target => {
          const player = document.querySelector('#audio-player');
          return !player.paused && player.currentTime > target + 0.1;
        }""",
        arg=expected_start,
        timeout=10_000,
    )
    player.evaluate("player => player.pause()")


def verify_search_listen_and_exports(page: Page, downloads: Path, artifacts: Path) -> None:
    page.wait_for_function(
        "document.querySelectorAll('#segment-list .segment').length === 2",
        timeout=30_000,
    )
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1 && document.querySelector('#audio-player').duration > 0",
        timeout=30_000,
    )

    page.locator("#search-input").fill(SMOKE_QUERY)
    page.wait_for_function(
        "document.querySelector('#search-count').textContent.trim() === '2 处'",
        timeout=30_000,
    )
    result_buttons = page.locator("#search-results button[data-result-index]")
    assert result_buttons.count() == 2, "搜索应显示两个不同时间位置的命中"
    save_screenshot(page, artifacts / "search-results.png")

    expected_results = [
        {"segment_index": 0, "start": 1.0},
        {"segment_index": 1, "start": 4.0},
    ]
    for result_index, expected in enumerate(expected_results):
        seek_and_listen(page, result_index, expected)

    page.locator("#search-input").fill(NO_MATCH_QUERY)
    page.locator("#empty-search").wait_for(state="visible")
    assert page.locator("#empty-search").inner_text().strip() == "没有找到符合条件的片段"
    assert page.locator("#search-count").inner_text().strip() == "0 处"
    assert page.locator("#search-results button[data-result-index]").count() == 0
    save_screenshot(page, artifacts / "no-results.png")

    page.locator("#search-clear").click()
    page.wait_for_function(
        """() => {
          const rows = [...document.querySelectorAll('#segment-list .segment')];
          return document.querySelector('#search-input').value === ''
            && document.querySelector('#search-count').textContent.trim() === ''
            && document.querySelector('#empty-search').hidden
            && rows.length === 2 && rows.every(row => !row.hidden)
            && document.querySelector('#segment-count').textContent.trim() === '2 段';
        }""",
        timeout=30_000,
    )
    assert page.locator("#search-clear").is_hidden(), "清空搜索后清除按钮应隐藏"
    save_screenshot(page, artifacts / "cleared-search.png")

    page.locator("#speaker-filter").select_option(f"speaker:{SMOKE_SPEAKER}")
    page.locator("#search-input").fill(SMOKE_QUERY)
    page.wait_for_function(
        """() => document.querySelector('#search-count').textContent.trim() === '1 处'
          && document.querySelectorAll('#search-results button[data-result-index]').length === 1
          && !document.querySelector('.segment[data-index="0"]').hidden
          && document.querySelector('.segment[data-index="1"]').hidden""",
        timeout=30_000,
    )

    expected_exports = {
        "txt": (
            "[00:00:01:000–00:00:03:500] 甲方："
            "发布计划将在四月开始，风险清单待确认。\n"
        ),
        "markdown": (
            "# 发言人摘要：甲方\n\n"
            "**00:00:01:000–00:00:03:500** 甲方："
            "发布计划将在四月开始，风险清单待确认。\n"
        ),
    }
    for format_name, expected_text in expected_exports.items():
        page.locator("#speaker-export-format").select_option(format_name)
        with page.expect_download(timeout=30_000) as download_event:
            page.locator("#speaker-export").click()
        download = download_event.value
        download_path = downloads / download.suggested_filename
        download.save_as(download_path)
        actual_text = download_path.read_text(encoding="utf-8")
        assert actual_text == expected_text, (
            f"按关键词和发言人筛选的 {format_name.upper()} 内容不符："
            f"{actual_text!r} != {expected_text!r}"
        )
    save_screenshot(page, artifacts / "filtered-exports.png")


def run() -> Path:
    for fixture in (SMOKE_AUDIO, SMOKE_SUBTITLES):
        if not fixture.is_file():
            raise FileNotFoundError(f"找不到本地冒烟 fixture：{fixture}")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke`；"
            "本脚本不会自动安装 Playwright 或浏览器。"
        ) from error

    artifacts = Path(tempfile.mkdtemp(prefix="meeting-transcript-search-listen-smoke-"))
    downloads = artifacts / "downloads"
    downloads.mkdir()
    data_dir = artifacts / "meeting-data"
    seed_fixture_transcript(data_dir)

    browser_errors: list[str] = []
    app = None
    browser = None
    context = None
    page = None
    completed = False
    try:
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = artifacts / "server.log"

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

            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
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

            app = start_app(port, environment, log_path)
            wait_for_server(app, base_url)
            page.goto(base_url, wait_until="networkidle")
            verify_search_listen_and_exports(page, downloads, artifacts)
            if browser_errors:
                raise AssertionError(
                    "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                    + "\n".join(browser_errors)
                )
            completed = True
    finally:
        (artifacts / "browser-errors.txt").write_text(
            "\n".join(browser_errors) + ("\n" if browser_errors else "无浏览器错误。\n"),
            encoding="utf-8",
        )
        if app is not None and app.poll() is None:
            stop_app(app)
        if context is not None:
            context.close()
        if browser is not None:
            browser.close()

    if completed and (artifacts / "server.log").exists():
        log = (artifacts / "server.log").read_text(encoding="utf-8", errors="replace")
        if "Traceback" in log:
            raise RuntimeError(f"网页服务日志包含异常，完整日志见 {artifacts / 'server.log'}")

    return artifacts


if __name__ == "__main__":
    artifact_dir = run()
    print("通过：当前会议搜索、两处定位与回听、清空恢复及筛选 TXT/Markdown 导出。")
    print(f"冒烟产物保留于：{artifact_dir}")
