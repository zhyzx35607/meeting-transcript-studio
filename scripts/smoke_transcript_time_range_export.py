"""通过真实浏览器验证导入 VTT 后按时间范围导出转写及无匹配提示。

脚本使用临时 VTT 文件，不会上传录音或调用转写模型。运行前准备 browser-smoke
依赖，并将 PLAYWRIGHT_BROWSERS_PATH 指向已有 Chromium 缓存。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


TARGET_SPEAKER = "林然（产品）"
OTHER_SPEAKER = "周宁"
VTT_CONTENT = f"""WEBVTT

00:00:00.000 --> 00:00:00.800
范围开始之前的内容。

00:00:01.000 --> 00:00:02.500
<v {TARGET_SPEAKER}>确认新版本周五发布。</v>

00:00:03.000 --> 00:00:04.000
<v {OTHER_SPEAKER}>研发团队提交测试结果。</v>

00:00:05.000 --> 00:00:06.000
开场补充。

00:00:07.000 --> 00:00:08.000
<v {TARGET_SPEAKER}>我再补充一项。</v>
"""


def visible_segment_indexes(page: Page) -> list[int]:
    return [
        int(segment.get_attribute("data-index"))
        for segment in page.locator("#segment-list .segment[data-index]").all()
        if segment.is_visible()
    ]


def wait_for_visible_segments(page: Page, expected: list[int]) -> None:
    page.wait_for_function(
        """expected => Array.from(
          document.querySelectorAll('#segment-list .segment[data-index]')
        ).filter(segment => {
          const style = window.getComputedStyle(segment);
          return style.display !== 'none' && style.visibility !== 'hidden'
            && segment.getClientRects().length > 0;
        }).map(segment => Number(segment.dataset.index)).join(',') === expected.join(',')""",
        arg=expected,
        timeout=30_000,
    )


def download_time_range_txt(page: Page, downloads: Path, filename: str) -> list[str]:
    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#time-range-export").click()
    download_path = downloads / filename
    download_event.value.save_as(download_path)
    return download_path.read_text(encoding="utf-8").splitlines()


def verify_time_range_export(page: Page, downloads: Path) -> None:
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('转写完成，共 5 段。')",
        timeout=30_000,
    )
    page.locator('#segment-list .segment[data-index="4"]').wait_for()
    assert page.locator("#segment-list .segment[data-index]").count() == 5, (
        "VTT 导入后未得到 5 段转写"
    )
    page.locator("#time-range-start").fill("1")
    page.locator("#time-range-end").fill("6")
    wait_for_visible_segments(page, [1, 2, 3])
    assert visible_segment_indexes(page) == [1, 2, 3], "1–6 秒筛选未仅显示相交片段"
    for index in (0, 4):
        assert not page.locator(
            f'#segment-list .segment[data-index="{index}"]'
        ).is_visible(), f"1–6 秒筛选后范围外片段仍可见（索引 {index}）"

    actual_lines = download_time_range_txt(page, downloads, "time-range-1-to-6.txt")
    expected_lines = [
        f"[00:00:01:000–00:00:02:500] {TARGET_SPEAKER}：确认新版本周五发布。",
        f"[00:00:03:000–00:00:04:000] {OTHER_SPEAKER}：研发团队提交测试结果。",
        "[00:00:05:000–00:00:06:000] 未标注：开场补充。",
    ]
    assert actual_lines == expected_lines, (
        f"时间范围下载的 TXT 内容不符：{actual_lines} != {expected_lines}"
    )

    page.locator("#time-range-start").fill("3.5")
    page.locator("#time-range-end").fill("5.5")
    wait_for_visible_segments(page, [2, 3])
    assert visible_segment_indexes(page) == [2, 3], "3.5–5.5 秒筛选未仅显示相交片段"
    for index in (0, 1, 4):
        assert not page.locator(
            f'#segment-list .segment[data-index="{index}"]'
        ).is_visible(), f"3.5–5.5 秒筛选后范围外片段仍可见（索引 {index}）"
    actual_lines = download_time_range_txt(page, downloads, "time-range-3-5-to-5-5.txt")
    expected_lines = [
        "[00:00:03:000–00:00:04:000] 周宁：研发团队提交测试结果。",
        "[00:00:05:000–00:00:06:000] 未标注：开场补充。",
    ]
    assert actual_lines == expected_lines, (
        f"既有 3.5–5.5 秒 TXT 检查不符：{actual_lines} != {expected_lines}"
    )

    page.locator("#time-range-start").fill("")
    page.locator("#time-range-end").fill("")
    wait_for_visible_segments(page, [0, 1, 2, 3, 4])
    assert visible_segment_indexes(page) == [0, 1, 2, 3, 4], "清空时间范围后未恢复全部片段"

    page.locator("#time-range-start").fill("8.1")
    page.locator("#time-range-end").fill("8.9")
    wait_for_visible_segments(page, [])
    assert visible_segment_indexes(page) == [], "无匹配时间范围后仍显示转写片段"
    page.locator("#time-range-export").click()
    page.wait_for_function(
        """() => {
          const status = document.querySelector('#time-range-export-status');
          return status && status.textContent.trim().length > 0
            && status.classList.contains('error');
        }""",
        timeout=30_000,
    )
    status = page.locator("#time-range-export-status").inner_text().strip()
    assert "时间范围" in status and ("没有" in status or "暂无" in status), (
        f"无匹配时间范围的导出提示不明确：{status}"
    )


def run() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先在当前 Python 环境安装 browser-smoke 依赖。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="transcript-time-range-export-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        data_dir.mkdir()
        vtt_path = temp_dir / "time-range-regression.vtt"
        vtt_path.write_text(VTT_CONTENT, encoding="utf-8")
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        app = None

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            browser_errors: list[str] = []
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
                page.locator("#file-input").set_input_files(vtt_path)
                verify_time_range_export(page, downloads)
                if browser_errors:
                    raise AssertionError(
                        "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                        + "\n".join(browser_errors)
                    )
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print("通过：真实导入五段 VTT 后，1–6 秒 TXT 下载内容及无匹配提示均符合预期。")


if __name__ == "__main__":
    run()
