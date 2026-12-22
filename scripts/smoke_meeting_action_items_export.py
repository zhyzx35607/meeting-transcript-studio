"""通过真实 Chromium 验证候选确认、编辑持久化及简体中文 Markdown/CSV 下载。

使用已安装的 browser-smoke 依赖及 Chromium，不下载浏览器：
    uv run --locked python scripts/smoke_meeting_action_items_export.py

PLAYWRIGHT_BROWSERS_PATH 可指向现有浏览器缓存，MTS_CHROMIUM_EXECUTABLE 可指定
现有 Chromium 可执行文件。会议副本、服务日志和实际下载文件均放在 TMPDIR 下。
"""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import smoke_meeting_action_items as meeting_smoke

if TYPE_CHECKING:
    from playwright.sync_api import Page


CSV_COLUMNS = [
    "行动项",
    "负责人",
    "截止日期",
    "状态",
    "发言人",
    "开始时间",
    "结束时间",
    "转写片段",
    "原文片段",
]


def read_items(page: Page) -> list[dict[str, object]]:
    return page.evaluate(
        """async () => {
          const response = await fetch('/api/action-items?status=all');
          if (!response.ok) throw new Error(`行动项读取失败：${response.status}`);
          return (await response.json()).items;
        }"""
    )


def verify_exports(page: Page, directory: Path, item: dict[str, object] | None = None) -> None:
    directory.mkdir()
    exports: dict[str, bytes] = {}
    for format_name, extension in (("markdown", "md"), ("csv", "csv")):
        with page.expect_download(timeout=30_000) as download_info:
            page.locator(f"#action-items-export-{format_name}").click()
        download = download_info.value
        assert download.suggested_filename == f"会议行动项.{extension}", "下载文件名不是简体中文。"
        destination = directory / download.suggested_filename
        download.save_as(destination)
        exports[format_name] = destination.read_bytes()

    markdown = exports["markdown"].decode("utf-8")
    assert exports["csv"].startswith(b"\xef\xbb\xbf"), "CSV 缺少供 Excel 识别的 UTF-8 BOM。"
    csv_text = exports["csv"].decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0] == CSV_COLUMNS, "CSV 未包含完整的简体中文表头。"
    if item is None:
        assert markdown == "# 会议行动项\n\n暂无行动项。\n", "未确认候选泄漏到了 Markdown。"
        assert rows == [CSV_COLUMNS], "未确认候选泄漏到了 CSV。"
    else:
        assert item["status"] == "open", "确认候选不应自动标记为完成。"
        assert markdown == (
            f"# 会议行动项\n\n- [ ] {item['text']}\n"
            f"  - 负责人：{item['assignee']}；截止日期：{item['due_date']}；"
            f"原文：{item['speaker']} 00:00:04–00:00:07\n"
            f"  - 转写片段 1：{item['source_text']}\n"
        ), "Markdown 的编辑字段、状态或来源锚点不正确。"
        assert rows == [
            CSV_COLUMNS,
            [
                item["text"],
                item["assignee"],
                item["due_date"],
                "未完成",
                item["speaker"],
                "00:00:04",
                "00:00:07",
                "1",
                item["source_text"],
            ],
        ], "CSV 的编辑字段、状态或来源锚点不正确。"
    for content in (markdown, csv_text):
        assert meeting_smoke.UNASSIGNED_TEXT not in content, "未勾选的候选出现在下载内容中。"
        assert meeting_smoke.SOURCE_SEGMENTS[1]["speaker"] not in content


def confirm_selected_candidate(page: Page) -> dict[str, object]:
    candidates = page.locator("#action-item-candidates-list .action-item-candidate")
    for index, segment in enumerate(meeting_smoke.SOURCE_SEGMENTS):
        candidate = candidates.nth(index)
        assert candidate.locator('[name="text"]').input_value() == segment["text"]
        label = candidate.locator(".action-item-candidate-source").inner_text()
        assert segment["text"] in label and segment["speaker"] in label
    candidates.nth(0).locator("[data-candidate-selected]").check()
    candidates.nth(1).locator("[data-candidate-selected]").uncheck()
    page.locator("#action-item-candidates-add").click()
    page.locator("#action-items-list .action-item").first.wait_for(state="visible")
    items = read_items(page)
    assert len(items) == 1, "添加所选时保存了未勾选的候选。"
    assert candidates.count() == 1, "未勾选的候选应保留在待确认区。"
    assert candidates.locator('[name="text"]').input_value() == meeting_smoke.UNASSIGNED_TEXT
    item = items[0]
    meeting_smoke.verify_item_metadata(item)
    expected = {
        **meeting_smoke.SOURCE_SEGMENTS[0],
        "source_text": meeting_smoke.SOURCE_TEXT,
        "segment_text": meeting_smoke.SOURCE_TEXT,
        "segment_index": 0,
        "char_start": 0,
        "char_end": len(meeting_smoke.SOURCE_TEXT),
        "assignee": meeting_smoke.INITIAL_ASSIGNEE,
        "due_date": meeting_smoke.INITIAL_DUE_DATE,
        "status": "open",
    }
    for field, value in expected.items():
        assert item[field] == value, f"确认后行动项的字段不正确：{field}"
    return item


def run() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke`，"
            "并使用已安装的 Chromium；本脚本不会下载浏览器。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-action-items-export-") as temporary:
        temporary_dir = Path(temporary)
        data_dir = temporary_dir / "meeting-data"
        environment = os.environ.copy()
        environment.update(TMPDIR=str(temporary_dir), MTS_DATA_DIR=str(data_dir))
        meeting_id = meeting_smoke.prepare_offline_meeting(data_dir)
        port = meeting_smoke.unused_port()
        base_url = f"http://127.0.0.1:{port}"
        app = meeting_smoke.start_app(port, environment, temporary_dir / "server.log")
        try:
            meeting_smoke.wait_for_server(app, base_url)
            with sync_playwright() as playwright:
                executable = os.environ.get("MTS_CHROMIUM_EXECUTABLE")
                browser = playwright.chromium.launch(
                    headless=True,
                    executable_path=str(Path(executable).expanduser()) if executable else None,
                    downloads_path=str(temporary_dir / "browser-downloads"),
                    env=environment,
                )
                try:
                    context = browser.new_context(accept_downloads=True)
                    page = context.new_page()
                    page.set_default_timeout(30_000)
                    browser_errors: list[str] = []
                    page.on(
                        "console",
                        lambda message: (
                            browser_errors.append(f"console.error: {message.text}")
                            if message.type == "error"
                            else None
                        ),
                    )
                    page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
                    page.on(
                        "response",
                        lambda response: (
                            browser_errors.append(f"HTTP {response.status}: {response.url}")
                            if response.status >= 500
                            else None
                        ),
                    )
                    page.goto(base_url, wait_until="networkidle")
                    meeting_smoke.open_saved_meeting(page, meeting_id)
                    assert read_items(page) == [], "合成会议不应预先包含行动项。"
                    page.locator("#action-items-suggest").click()
                    page.wait_for_function(
                        "document.querySelectorAll("
                        "'#action-item-candidates-list .action-item-candidate').length === 2"
                    )
                    assert read_items(page) == [], "生成候选不应直接保存行动项。"
                    verify_exports(page, temporary_dir / "before-confirmation")
                    print(
                        "通过：从已有会议结果打开详情；生成 2 条候选，未确认时 Markdown/CSV 均为空。"
                    )

                    item = confirm_selected_candidate(page)
                    edited = meeting_smoke.edit_item(page, item)
                    meeting_smoke.refresh_and_verify(page, meeting_id, edited)
                    meeting_smoke.verify_source_jump(page, edited)
                    verify_exports(page, temporary_dir / "after-edit", edited)
                    persisted = json.loads(
                        (data_dir / "meetings" / meeting_id / "action_items.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    assert persisted == [edited], "磁盘行动项与刷新后的 UI/API 不一致。"
                    assert not browser_errors, "浏览器检查失败：\n" + "\n".join(browser_errors)
                    print(
                        "通过：仅确认所选候选；编辑内容、负责人和日期后刷新，"
                        "原文、发言人与 00:04–00:07 锚点不变。"
                    )
                    print(
                        "通过：真实下载简体中文 Markdown/CSV，核对完整字段、CSV BOM 及未选候选排除；"
                        "浏览器异常/5xx 为 0。"
                    )
                finally:
                    browser.close()
        finally:
            meeting_smoke.stop_app(app)


if __name__ == "__main__":
    run()
