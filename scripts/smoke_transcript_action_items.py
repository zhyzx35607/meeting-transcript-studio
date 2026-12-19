"""通过本地工作台和真实 Chromium 验证转写行动项及 Markdown 导出。"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright
from smoke_action_items import start_app, stop_app, unused_port, wait_for_server

NO_ACTION_TEXT = "今天会议室的窗外阳光很好。"
ACTION_TEXT = "参会者甲负责在2026年12月20日前提交预算方案。"


def save_transcript(base_url: str, text: str) -> None:
    payload = {
        "segments": [
            {"start": 4.0, "end": 7.0, "text": text, "speaker": "发言人甲"}
        ]
    }
    request = Request(
        f"{base_url}/api/transcript/save",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"保存样例转写失败：HTTP {response.status}")


def verify_empty_prompts(page, base_url: str) -> None:
    items = page.locator("#action-items-list")
    assert "尚无转录内容" in items.inner_text(), "空工作台没有显示明确提示。"

    page.locator("#action-items-suggest").click()
    assert page.locator("#status").inner_text() == "请先导入并转写会议音频。"

    save_transcript(base_url, NO_ACTION_TEXT)
    page.reload(wait_until="networkidle")
    page.locator('#segment-list .segment[data-index="0"]').wait_for()
    page.locator("#action-items-suggest").click()
    candidate_status = page.locator("#action-item-candidates-status")
    candidate_status.wait_for(state="visible")
    assert candidate_status.inner_text() == (
        "没有发现明确的待办表述。你可以从某段转写旁手动添加。"
    )
    assert page.locator("#status").inner_text() == "没有发现明确的行动项候选。"


def verify_candidate_and_export(page, base_url: str, temp_dir: Path) -> None:
    save_transcript(base_url, ACTION_TEXT)
    page.reload(wait_until="networkidle")
    page.locator('#segment-list .segment[data-index="0"]').wait_for()
    page.locator("#action-items-suggest").click()
    page.wait_for_function(
        "document.querySelectorAll('#action-item-candidates-list .action-item-candidate').length > 0",
        timeout=30_000,
    )

    candidates = page.locator("#action-item-candidates-list .action-item-candidate")
    candidate = candidates.first
    task_text = candidate.locator('[name="text"]').input_value().strip()
    assert task_text, "没有生成可确认的行动项。"
    candidate.locator('[name="assignee"]').fill("")
    candidate.locator("[data-candidate-selected]").check()
    candidate_source = candidate.locator(".action-item-candidate-source").inner_text()
    page.locator("#action-item-candidates-add").click()
    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === 1",
        timeout=30_000,
    )

    item = page.locator("#action-items-list .action-item").first
    assert item.locator('[name="text"]').input_value() == task_text
    assert item.locator('[name="assignee"]').input_value() == ""
    source = item.locator(".action-item-source").inner_text()
    assert "发言人甲" in source and "00:04" in source
    assert ACTION_TEXT in source and ACTION_TEXT in candidate_source

    with page.expect_download(timeout=30_000) as download_info:
        page.locator("#action-items-export-markdown").click()
    download = download_info.value
    assert download.suggested_filename == "会议行动项.md"
    export_path = temp_dir / download.suggested_filename
    download.save_as(export_path)
    markdown = export_path.read_text(encoding="utf-8")
    assert task_text in markdown
    assert "负责人：未指定" in markdown
    assert "发言人甲" in markdown
    assert "00:00:04" in markdown and "00:00:07" in markdown
    assert ACTION_TEXT in markdown


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="transcript-action-items-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["TMPDIR"] = str(temp_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        app = start_app(port, environment, temp_dir / "server.log")
        try:
            wait_for_server(app, base_url)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                browser_errors: list[str] = []
                page.on(
                    "console",
                    lambda message: browser_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on("pageerror", lambda error: browser_errors.append(str(error)))
                page.on(
                    "response",
                    lambda response: browser_errors.append(
                        f"HTTP {response.status}: {response.url}"
                    )
                    if response.status >= 500
                    else None,
                )
                try:
                    page.goto(base_url, wait_until="networkidle")
                    verify_empty_prompts(page, base_url)
                    verify_candidate_and_export(page, base_url, temp_dir)
                    if browser_errors:
                        raise AssertionError(
                            "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                            + "\n".join(browser_errors)
                        )
                finally:
                    context.close()
                    browser.close()
        finally:
            stop_app(app)
    print("通过：空状态、无候选提示、来源追溯及 Markdown 导出均已验证。")


if __name__ == "__main__":
    run()
