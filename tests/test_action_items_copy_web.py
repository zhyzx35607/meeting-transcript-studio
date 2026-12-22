"""Exercise filtered Markdown copying and clipboard failures in the real app."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

from test_speaker_stats_web import _launch_browser, _load_playwright, _run_real_app

SEGMENTS = [
    {"start": 1.0, "end": 2.0, "text": "提交预算方案。", "speaker": "主持人"},
    {"start": 2.0, "end": 3.0, "text": "复核预算方案。", "speaker": "主持人"},
    {"start": 3.0, "end": 4.0, "text": "更新项目议程。", "speaker": "主持人"},
    {"start": 4.0, "end": 5.0, "text": "整理交付清单。", "speaker": "主持人"},
]


def test_copy_markdown_uses_all_action_item_filters_and_reports_failures(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data", SEGMENTS) as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.add_init_script("""
                window.copiedMarkdown = [];
                Object.defineProperty(navigator, 'clipboard', {
                    configurable: true,
                    value: {
                        writeText: async (value) => { window.copiedMarkdown.push(value); },
                    },
                });
            """)
            assignees = ["参会者甲", "参会者甲", "参会者乙", "参会者甲"]
            due_dates = ["2026-12-20", "2026-12-20", "2026-12-20", "2026-12-21"]
            for index, (assignee, due_date) in enumerate(zip(assignees, due_dates, strict=True)):
                response = page.request.post(
                    f"{base_url}/api/action-items",
                    data={"segment_index": index, "assignee": assignee, "due_date": due_date},
                )
                assert response.ok
                if index != 1:
                    item_id = response.json()["item"]["id"]
                    response = page.request.patch(
                        f"{base_url}/api/action-items/{item_id}", data={"status": "done"}
                    )
                    assert response.ok

            page.goto(base_url)
            page.locator("#action-items-list .action-item").first.wait_for()
            page.locator("#action-items-filter").select_option("done")
            page.locator("#action-items-assignee-filter").select_option("参会者甲")
            with page.expect_response(
                lambda response: "/api/action-items?" in response.url
                and "due_date=2026-12-20" in response.url
            ):
                page.locator("#action-items-due-date-filter").fill("2026-12-20")
            page.wait_for_function(
                "document.querySelectorAll('#action-items-list .action-item').length === 1"
            )

            query = urlencode(
                {
                    "format": "markdown",
                    "status": "done",
                    "assignee": "参会者甲",
                    "due_date": "2026-12-20",
                }
            )
            expected = page.request.get(f"{base_url}/api/action-items/export?{query}").text()
            assert "- [x] 提交预算方案。" in expected
            assert "负责人：参会者甲；截止日期：2026-12-20；原文：主持人" in expected
            for segment in SEGMENTS[1:]:
                assert segment["text"] not in expected

            copy_button = page.locator("#action-items-copy-markdown")
            copy_button.click()
            page.wait_for_function("window.copiedMarkdown.length === 1")
            assert page.evaluate("window.copiedMarkdown") == [expected]
            status = page.locator("#action-items-export-status")
            playwright.expect(status).to_have_text("当前筛选的行动项已复制为 Markdown。")
            playwright.expect(copy_button).to_be_enabled()

            page.evaluate("""() => {
                Object.defineProperty(navigator, 'clipboard', {
                    configurable: true,
                    value: undefined,
                });
                window.copyFallbackCalls = [];
                document.execCommand = (command) => {
                    window.copyFallbackCalls.push(command);
                    return false;
                };
                window.textareasBeforeCopy = document.querySelectorAll('textarea').length;
            }""")
            copy_button.click()
            page.wait_for_function("window.copyFallbackCalls.length === 1")
            playwright.expect(copy_button).to_be_enabled()
            assert page.evaluate("window.copyFallbackCalls") == ["copy"]
            assert "失败" in status.inner_text()
            assert page.evaluate("document.querySelectorAll('textarea').length") == page.evaluate(
                "window.textareasBeforeCopy"
            )
            assert page.evaluate("window.copiedMarkdown") == [expected]

            page.route(
                "**/api/action-items/export?*",
                lambda route: route.fulfill(
                    status=500,
                    content_type="application/json",
                    body='{"detail":"行动项导出暂时不可用。"}',
                ),
            )
            copy_button.click()
            playwright.expect(status).to_have_text("行动项导出暂时不可用。")
            playwright.expect(copy_button).to_be_enabled()
            assert page.evaluate("window.copyFallbackCalls") == ["copy"]
        finally:
            browser.close()
