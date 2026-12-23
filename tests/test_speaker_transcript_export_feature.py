"""真实工作台中发言人筛选导出控件的端到端验证。"""

from __future__ import annotations

from pathlib import Path

from test_speaker_stats_web import _launch_browser, _load_playwright, _run_real_app

SEGMENTS = [
    {"start": 0.0, "end": 1.0, "text": "确认首项安排。", "speaker": "甲方"},
    {"start": 1.0, "end": 2.0, "text": "研发补充进度。", "speaker": "乙方"},
    {"start": 2.0, "end": 3.0, "text": "确认交付时间。", "speaker": "甲方"},
    {"start": 3.0, "end": 4.0, "text": "未标注的结论。", "speaker": None},
    {"start": 4.0, "end": 5.0, "text": "Die Straße ist breit.", "speaker": "甲方"},
]


def test_speaker_filter_exports_selected_content_in_selected_format(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data", SEGMENTS) as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page(accept_downloads=True)
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()

            export_button = page.locator("#speaker-export")
            assert export_button.is_disabled()

            page.locator("#speaker-filter").select_option(label="甲方")
            assert export_button.is_enabled()
            page.locator("#speaker-export-format").select_option("markdown")
            assert export_button.inner_text() == "导出筛选结果 Markdown"

            with page.expect_download() as download_event:
                export_button.click()
            download = download_event.value
            assert download.suggested_filename == "甲方-transcript.md"
            markdown_path = tmp_path / download.suggested_filename
            download.save_as(markdown_path)
            markdown = markdown_path.read_text(encoding="utf-8")
            assert "# 发言人摘要：甲方" in markdown
            assert "确认首项安排。" in markdown
            assert "确认交付时间。" in markdown
            assert "研发补充进度。" not in markdown
            assert "未标注的结论。" not in markdown
            playwright.expect(page.locator("#speaker-export-status")).to_contain_text(
                "已导出（发言人“甲方”）Markdown。"
            )

            page.locator("#speaker-export-format").select_option("txt")
            page.locator("#time-range-start").fill("0.5")
            page.locator("#time-range-end").fill("1.5")
            assert page.locator("#segment-list .segment[data-index=\"0\"]").is_visible()
            assert page.locator("#segment-list .segment[data-index=\"2\"]").is_hidden()
            with page.expect_download() as download_event:
                export_button.click()
            range_download = download_event.value
            range_path = tmp_path / "speaker-time-range.txt"
            range_download.save_as(range_path)
            range_text = range_path.read_text(encoding="utf-8")
            assert range_text.splitlines() == [
                "[00:00:00:000–00:00:01:000] 甲方：确认首项安排。"
            ]
            assert "确认交付时间。" not in range_text
            playwright.expect(page.locator("#speaker-export-status")).to_contain_text(
                "时间 0.5–1.5 秒"
            )
            page.locator("#time-range-start").fill("")
            page.locator("#time-range-end").fill("")

            page.locator("#speaker-filter").select_option("unlabeled")
            assert export_button.is_enabled()
            assert export_button.inner_text() == "导出筛选结果 TXT"

            with page.expect_download() as download_event:
                export_button.click()
            download = download_event.value
            assert download.suggested_filename == "transcript.txt"
            text_path = tmp_path / download.suggested_filename
            download.save_as(text_path)
            text = text_path.read_text(encoding="utf-8")
            assert text.splitlines() == ["[00:00:03:000–00:00:04:000] 未标注：未标注的结论。"]
            assert "确认首项安排。" not in text
            assert "研发补充进度。" not in text

            page.locator("#speaker-filter").select_option(label="甲方")
            page.locator("#search-input").fill("STRASSE")
            german_segment = page.locator('#segment-list .segment[data-index="4"]')
            german_segment.wait_for(state="visible")
            assert export_button.is_enabled()
            with page.expect_download() as download_event:
                export_button.click()
            download = download_event.value
            search_path = tmp_path / "search-results.txt"
            download.save_as(search_path)
            search_text = search_path.read_text(encoding="utf-8")
            assert "Die Straße ist breit." in search_text
            assert "确认首项安排。" not in search_text
        finally:
            browser.close()
