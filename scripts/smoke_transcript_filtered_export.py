"""在真实工作台中验证发言人与时间范围组合筛选及 TXT 导出。

脚本使用脱敏的 ``short.wav`` 和临时会议记录，不调用语音识别模型；它通过会议选择
接口载入样例，使用浏览器控件筛选并实际下载 TXT，再解析下载内容核对发言人、正文和
原始时间戳。冒烟失败会以非零状态退出，供 CI 直接阻断流程。
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_speaker_filter_export import (
    TARGET_SEGMENTS,
    TARGET_SPEAKER,
    seed_meeting,
    select_meeting,
)
from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RANGE_START = 6.5
RANGE_END = 7.5
NO_MATCH_QUERY = "不存在的会议原话"
NO_MATCH_EXPORT_MESSAGE = "没有找到符合筛选条件的转写片段，请检查关键词和筛选条件后重试"
NO_MATCH_RANGE_MESSAGE = "指定时间范围内没有找到符合条件的转写片段，请调整时间或筛选条件后重试。"
MISSING_RANGE_MESSAGE = "请同时填写起始和结束时间，时间范围筛选暂未生效。"
INVALID_RANGE_MESSAGE = "时间范围必须填写有限的非负秒数，当前时间范围筛选暂未生效。"
REVERSED_RANGE_MESSAGE = "起始时间不能晚于结束时间，时间范围筛选暂未生效。"
TXT_LINE_PATTERN = re.compile(
    r"^\[(?P<start>\d{2}:\d{2}:\d{2}:\d{3})–(?P<end>\d{2}:\d{2}:\d{2}:\d{3})\] "
    r"(?P<speaker>[^：]+)：(?P<text>.*)$"
)


def visible_segment_indexes(page: Page) -> list[int]:
    return [
        int(row.get_attribute("data-index"))
        for row in page.locator("#segment-list .segment[data-index]").all()
        if row.is_visible()
    ]


def wait_for_visible_indexes(page: Page, expected: list[int]) -> None:
    page.wait_for_function(
        """expected => Array.from(
          document.querySelectorAll('#segment-list .segment[data-index]')
        ).filter(row => !row.hidden).map(row => Number(row.dataset.index)).join(',')
          === expected.join(',')""",
        arg=expected,
        timeout=30_000,
    )


def timestamp_seconds(value: str) -> float:
    hours, minutes, seconds, milliseconds = (int(part) for part in value.split(":"))
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000


def parse_txt_lines(lines: list[str]) -> list[dict[str, object]]:
    parsed: list[dict[str, object]] = []
    for line in lines:
        match = TXT_LINE_PATTERN.fullmatch(line)
        assert match, f"下载 TXT 行格式不符：{line!r}"
        parsed.append(
            {
                "start": timestamp_seconds(match["start"]),
                "end": timestamp_seconds(match["end"]),
                "speaker": match["speaker"],
                "text": match["text"],
            }
        )
    return parsed


def download_filtered_txt(page: Page, downloads: Path) -> tuple[Path, list[str]]:
    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#speaker-export").click()
    download_path = downloads / "filtered-transcript.txt"
    download_event.value.save_as(download_path)
    page.wait_for_function(
        """() => document.querySelector('#speaker-export-status-message').textContent.trim()
          .includes('已导出')""",
        timeout=30_000,
    )
    return download_path, download_path.read_text(encoding="utf-8").splitlines()


def verify_download(lines: list[str]) -> None:
    parsed = parse_txt_lines(lines)
    assert len(parsed) == 1, f"6.5–7.5 秒筛选应导出 1 段，实际为 {len(parsed)} 段"
    item = parsed[0]
    expected = TARGET_SEGMENTS[3]
    assert item["speaker"] == TARGET_SPEAKER, f"导出发言人不符：{item['speaker']!r}"
    assert item["text"] == expected["text"], f"导出正文不符：{item['text']!r}"
    assert item["start"] == expected["start"] and item["end"] == expected["end"], (
        f"导出原始时间戳不符：{item['start']}–{item['end']}"
    )
    assert item["start"] <= RANGE_END and item["end"] >= RANGE_START, (
        "导出片段未与 6.5–7.5 秒范围相交"
    )


def assert_range_message(page: Page, start: str, end: str, message: str) -> None:
    page.locator("#time-range-start").fill(start)
    page.locator("#time-range-end").fill(end)
    page.wait_for_function(
        "expected => document.querySelector('#time-range-export-status').textContent.trim() === expected",
        arg=message,
        timeout=30_000,
    )
    status = page.locator("#time-range-export-status")
    assert status.evaluate("element => element.classList.contains('error')")


def run() -> None:
    recording = ROOT / "tests" / "fixtures" / "short.wav"
    if not recording.is_file():
        raise FileNotFoundError(f"找不到脱敏冒烟录音：{recording}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先在当前 Python 环境安装 browser-smoke 依赖。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="transcript-filtered-export-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        meeting_id = seed_meeting(
            data_dir,
            meeting_name="发言人和时间范围导出冒烟",
            segments=TARGET_SEGMENTS,
            speakers=[TARGET_SPEAKER, "周宁"],
            audio_duration=10.0,
        )
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        app = None
        browser_errors: list[str] = []

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            page.on(
                "console",
                lambda message: browser_errors.append(
                    f"console.error: {message.text} ({message.location})"
                )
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
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                select_meeting(page, meeting_id)
                page.wait_for_function(
                    "document.querySelectorAll('#segment-list .segment').length === 4",
                    timeout=30_000,
                )

                page.locator("#speaker-filter").select_option(f"speaker:{TARGET_SPEAKER}")
                page.locator("#time-range-start").fill(str(RANGE_START))
                page.locator("#time-range-end").fill(str(RANGE_END))
                wait_for_visible_indexes(page, [3])
                assert visible_segment_indexes(page) == [3]
                assert page.locator("#segment-count").inner_text().strip() == "1 / 4 段"
                download_path, download_lines = download_filtered_txt(page, downloads)
                verify_download(download_lines)

                page.locator("#search-input").fill(NO_MATCH_QUERY)
                wait_for_visible_indexes(page, [])
                assert page.locator("#empty-search").inner_text().strip() == "没有找到符合条件的片段"
                page.locator("#speaker-export").click()
                page.wait_for_function(
                    "expected => document.querySelector('#speaker-export-status-message').textContent.trim() === expected",
                    arg=NO_MATCH_EXPORT_MESSAGE,
                    timeout=30_000,
                )
                assert page.locator("#speaker-export-status").evaluate(
                    "element => element.classList.contains('error')"
                )

                page.locator("#search-input").fill("")
                assert_range_message(page, "1", "", MISSING_RANGE_MESSAGE)
                assert visible_segment_indexes(page) == [0, 3]
                assert_range_message(page, "not-a-number", "2", INVALID_RANGE_MESSAGE)
                assert visible_segment_indexes(page) == [0, 3]
                assert_range_message(page, "-1", "2", INVALID_RANGE_MESSAGE)
                assert visible_segment_indexes(page) == [0, 3]
                assert_range_message(page, "Infinity", "2", INVALID_RANGE_MESSAGE)
                assert visible_segment_indexes(page) == [0, 3]
                assert_range_message(page, "8", "6", REVERSED_RANGE_MESSAGE)
                assert visible_segment_indexes(page) == [0, 3]

                page.locator("#time-range-start").fill("8.5")
                page.locator("#time-range-end").fill("9")
                wait_for_visible_indexes(page, [])
                page.locator("#time-range-export").click()
                page.wait_for_function(
                    "expected => document.querySelector('#time-range-export-status').textContent.trim() === expected",
                    arg=NO_MATCH_RANGE_MESSAGE,
                    timeout=30_000,
                )
                assert page.locator("#time-range-export-status").evaluate(
                    "element => element.classList.contains('error')"
                )
            finally:
                if app is not None and app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

        if browser_errors:
            raise AssertionError(
                "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                + "\n".join(browser_errors)
            )
        print("通过：已通过会议选择接口载入脱敏样例并启动真实本地工作台。")
        print("通过：林然（产品）+ 6.5–7.5 秒实际下载 TXT，并核对发言人、正文和原始时间戳。")
        print(f"下载内容：{download_lines[0]}")
        print("通过：无匹配关键词、无匹配时间范围及缺失/非法/负数/无穷/逆序范围提示均符合预期。")
        print(f"下载文件：{download_path.name}")


if __name__ == "__main__":
    run()
