"""在真实浏览器中验证会议行动项的创建、筛选、回听、导出和持久化。

脚本上传原创 WAV 录音并调用真实转写模型，不使用预置转写文本或模拟接口。
运行前安装浏览器冒烟依赖并准备 Chromium：
    uv sync --extra browser-smoke
    uv run playwright install chromium
    uv run python scripts/smoke_action_items.py
"""

from __future__ import annotations

import atexit
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / ".smoke-model-cache"
RECORDING = ROOT / "tests" / "fixtures" / "search-and-correction.wav"
TASKS = (
    {
        "text": "整理 Orion 发布安排并同步团队。",
        "assignee": "项目组",
        "due_date": "2027-01-15",
    },
    {
        "text": "确认 Orion 上线时间。",
        "assignee": "运营组",
        "due_date": "2027-02-01",
    },
)


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(port: int, environment: dict[str, str], log_path: Path) -> subprocess.Popen[bytes]:
    command = [
        sys.executable,
        "-c",
        f"from meeting_transcript_studio.web import serve; serve(host='127.0.0.1', port={port})",
    ]
    log_file = log_path.open("ab")
    process = subprocess.Popen(
        command,
        cwd=ROOT,
        env=environment,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    process._smoke_log_file = log_file  # type: ignore[attr-defined]
    return process


def stop_app(process: subprocess.Popen[bytes]) -> None:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    log_file = getattr(process, "_smoke_log_file", None)
    if log_file:
        log_file.close()


def wait_for_server(process: subprocess.Popen[bytes], url: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("网页服务意外退出，请检查服务日志。")
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时。")


def transcript_record(base_url: str) -> dict[str, object]:
    with urllib.request.urlopen(f"{base_url}/api/transcript", timeout=10) as response:
        return json.loads(response.read())


def action_items(base_url: str) -> list[dict[str, object]]:
    with urllib.request.urlopen(f"{base_url}/api/action-items?status=all", timeout=10) as response:
        return json.loads(response.read())["items"]


def wait_for_transcription(page: Page) -> None:
    page.wait_for_function(
        "document.querySelectorAll('#segment-list .segment').length > 0",
        timeout=900_000,
    )
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=30_000,
    )


def create_from_segment(page: Page, index: int, task: dict[str, str], expected_count: int) -> None:
    row = page.locator(f'.segment[data-index="{index}"]')
    row.locator('[data-action="add-action-item"]').click()
    form = page.locator(f'.segment[data-index="{index}"] .action-item-form')
    form.locator('[name="text"]').fill(task["text"])
    form.locator('[name="assignee"]').fill(task["assignee"])
    form.locator('[name="due_date"]').fill(task["due_date"])
    form.locator('[data-action="save-action-item"]').click()
    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === "
        f"{expected_count}",
        timeout=30_000,
    )


def split_segment(page: Page, index: int, text: str, expected_count: int) -> None:
    row = page.locator(f'.segment[data-index="{index}"]')
    row.locator('[data-action="edit"]').click()
    editor = page.locator(f'.segment[data-index="{index}"] .segment-editor')
    split_at = text.find(" ", len(text) // 2)
    if split_at <= 0 or split_at >= len(text) - 1:
        split_at = text.rfind(" ", 1, len(text) - 1)
    assert 0 < split_at < len(text) - 1, f"无法拆分过短的原文片段：{text!r}"
    editor.evaluate("(textarea, offset) => textarea.setSelectionRange(offset, offset)", split_at)
    row.locator('[data-action="split"]').click()
    page.wait_for_function(
        "document.querySelectorAll('#segment-list .segment').length === "
        f"{expected_count}",
        timeout=30_000,
    )
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.segments.length === expected;
        }""",
        expected_count,
        timeout=30_000,
    )


def verify_filtering(page: Page, first_item: dict[str, object], second_item: dict[str, object]) -> None:
    rows = page.locator("#action-items-list .action-item")
    page.locator("#action-items-assignee-filter").select_option(label=str(first_item["assignee"]))
    page.wait_for_function("document.querySelectorAll('#action-items-list .action-item').length === 1")
    assert str(first_item["text"]) in rows.first.inner_text()
    assert str(first_item["source_text"]) in rows.first.locator(".action-item-source").inner_text()

    page.locator("#action-items-assignee-filter").select_option("all")
    page.locator("#action-items-due-date-filter").fill(str(second_item["due_date"]))
    page.locator("#action-items-due-date-filter").dispatch_event("change")
    page.wait_for_function("document.querySelectorAll('#action-items-list .action-item').length === 1")
    assert str(second_item["text"]) in rows.first.inner_text()
    assert str(second_item["source_text"]) in rows.first.locator(".action-item-source").inner_text()

    page.locator("#action-items-due-date-filter").fill("")
    page.locator("#action-items-due-date-filter").dispatch_event("change")
    page.wait_for_function("document.querySelectorAll('#action-items-list .action-item').length === 2")


def click_source_and_verify_audio(page: Page, item: dict[str, object]) -> None:
    item_row = page.locator(".action-item").filter(has_text=str(item["text"]))
    item_row.locator("[data-action-item-seek]").click()
    page.wait_for_function(
        """expected => {
          const player = document.querySelector('#audio-player');
          return Math.abs(player.currentTime - expected) < 1
            && !player.paused
            && !document.querySelector('#playback-location').hidden;
        }""",
        float(item["start"]),
        timeout=15_000,
    )
    actual = page.locator("#audio-player").evaluate("player => player.currentTime")
    assert abs(actual - float(item["start"])) < 1, (
        f"行动项未跳转到对应录音位置：{actual} != {item['start']}"
    )
    assert page.locator("#playback-location-text").inner_text() == item["source_text"]


def verify_exports(page: Page, download_dir: Path, expected_items: list[dict[str, object]]) -> None:
    page.locator("#action-items-assignee-filter").select_option("all")
    page.locator("#action-items-due-date-filter").fill("")
    page.locator("#action-items-due-date-filter").dispatch_event("change")
    page.wait_for_function("document.querySelectorAll('#action-items-list .action-item').length === 2")

    with page.expect_download(timeout=30_000) as event:
        page.locator("#action-items-export-markdown").click()
    markdown_path = download_dir / "meeting-action-items.md"
    event.value.save_as(markdown_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    for item in expected_items:
        assert str(item["text"]) in markdown
        assert str(item["source_text"]) in markdown
        assert str(item["assignee"]) in markdown

    with page.expect_download(timeout=30_000) as event:
        page.locator("#action-items-export-csv").click()
    csv_path = download_dir / "meeting-action-items.csv"
    event.value.save_as(csv_path)
    csv_content = csv_path.read_text(encoding="utf-8-sig")
    assert "原文片段" in csv_content and "项目组" in csv_content and "运营组" in csv_content
    for item in expected_items:
        assert str(item["source_text"]) in csv_content


def run() -> None:
    TEMP_ROOT.mkdir(exist_ok=True)
    atexit.register(shutil.rmtree, TEMP_ROOT, ignore_errors=True)
    # Keep app uploads, browser profiles, model files and downloaded browsers in this workspace.
    os.environ["TMPDIR"] = str(TEMP_ROOT)
    tempfile.tempdir = str(TEMP_ROOT)
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(TEMP_ROOT / "playwright-browsers")
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到原创冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 并执行 `uv run playwright install chromium`。"
        ) from error

    environment = os.environ.copy()
    environment["MTS_LANGUAGE"] = "en"
    environment["MTS_MODEL"] = environment.get("MTS_MODEL", "tiny.en")
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"

    with tempfile.TemporaryDirectory(prefix="meeting-action-items-smoke-", dir=TEMP_ROOT) as temporary:
        temp_dir = Path(temporary)
        environment["MTS_DATA_DIR"] = str(temp_dir / "meeting-data")
        environment["MTS_MODEL_CACHE"] = str(TEMP_ROOT / "meeting-action-items-models")
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.locator("#file-input").set_input_files(RECORDING)
                wait_for_transcription(page)

                record = transcript_record(base_url)
                segments = record["segments"]
                assert len(segments) >= 2, "真实转写至少需要两段才能验证不同片段的行动项关联"
                recognized = " ".join(str(segment["text"]) for segment in segments)
                assert recognized.casefold().count("orion") == 2, (
                    f"未得到预期的真实转写稿：{recognized}"
                )
                # 两条行动项都先关联第二段；稍后拆分第一段，验证锚点随片段索引变化。
                anchor_index = 1
                for count, task in enumerate(TASKS, start=1):
                    create_from_segment(page, anchor_index, task, count)

                created = action_items(base_url)
                assert len(created) == 2
                created_by_text = {str(item["text"]): item for item in created}
                assert set(created_by_text) == {task["text"] for task in TASKS}
                original_anchor = segments[anchor_index]
                for task in TASKS:
                    item = created_by_text[task["text"]]
                    assert item["assignee"] == task["assignee"]
                    assert item["due_date"] == task["due_date"]
                    assert item["segment_index"] == anchor_index
                    assert item["source_text"] == original_anchor["text"]
                    assert item["start"] == original_anchor["start"]
                    assert item["end"] == original_anchor["end"]

                split_segment(page, 0, str(segments[0]["text"]), len(segments) + 1)
                shifted_segments = transcript_record(base_url)["segments"]
                assert len(shifted_segments) == len(segments) + 1
                assert " ".join(
                    [str(shifted_segments[0]["text"]), str(shifted_segments[1]["text"])]
                ) == str(segments[0]["text"])
                assert shifted_segments[2]["text"] == original_anchor["text"]
                # Wait for the editor's queued save and anchor update to finish.
                page.wait_for_function(
                    """async expected => {
                      const response = await fetch('/api/action-items?status=all');
                      const data = await response.json();
                      return data.items.length === 2
                        && data.items.every(item => item.segment_index === expected);
                    }""",
                    anchor_index + 1,
                    timeout=30_000,
                )
                created = action_items(base_url)
                created_by_text = {str(item["text"]): item for item in created}
                for task in TASKS:
                    item = created_by_text[task["text"]]
                    assert item["segment_index"] == anchor_index + 1
                    assert item["source_text"] == original_anchor["text"]
                    assert item["segment_text"] == original_anchor["text"]
                    assert item["start"] == original_anchor["start"]
                    assert item["end"] == original_anchor["end"]

                first_item = created_by_text[TASKS[0]["text"]]
                second_item = created_by_text[TASKS[1]["text"]]
                verify_filtering(page, first_item, second_item)
                click_source_and_verify_audio(page, first_item)

                first_row = page.locator(".action-item").filter(has_text=TASKS[0]["text"])
                first_row.locator("[data-action-item-status]").check()
                page.wait_for_function(
                    """async () => {
                      const response = await fetch('/api/action-items?status=done');
                      const data = await response.json();
                      return data.items.length === 1
                        && data.items[0].text === '整理 Orion 发布安排并同步团队。';
                    }""",
                    timeout=30_000,
                )
                completed = next(
                    item for item in action_items(base_url)
                    if item["text"] == TASKS[0]["text"]
                )
                assert completed["status"] == "done"

                done_filter = page.locator("#action-items-filter")
                done_filter.select_option("done")
                page.wait_for_function("document.querySelectorAll('#action-items-list .action-item').length === 1")
                done_row = page.locator("#action-items-list .action-item").first
                assert TASKS[0]["text"] in done_row.inner_text()
                assert str(first_item["source_text"]) in done_row.locator(
                    ".action-item-source"
                ).inner_text()
                done_filter.select_option("open")
                page.wait_for_function("document.querySelectorAll('#action-items-list .action-item').length === 1")
                open_row = page.locator("#action-items-list .action-item").first
                assert TASKS[1]["text"] in open_row.inner_text()
                assert str(second_item["source_text"]) in open_row.locator(
                    ".action-item-source"
                ).inner_text()
                done_filter.select_option("all")

                # Reload the page after saving to verify the task remains attached to its segment.
                page.reload(wait_until="networkidle")
                page.wait_for_function("document.querySelectorAll('#action-items-list .action-item').length === 2")
                persisted = action_items(base_url)
                persisted_by_text = {str(item["text"]): item for item in persisted}
                assert set(persisted_by_text) == {task["text"] for task in TASKS}
                for task in TASKS:
                    item = persisted_by_text[task["text"]]
                    assert item["segment_index"] == anchor_index + 1
                    assert item["source_text"] == original_anchor["text"]
                    assert item["segment_text"] == original_anchor["text"]
                    assert item["start"] == original_anchor["start"]
                    assert item["end"] == original_anchor["end"]
                assert persisted_by_text[TASKS[0]["text"]]["status"] == "done"
                click_source_and_verify_audio(page, persisted_by_text[TASKS[1]["text"]])
                verify_exports(page, downloads, persisted)
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print("通过：真实录音转写、片段行动项创建、负责人和日期筛选、原声定位、状态更新、刷新持久化及 Markdown/CSV 导出。")


if __name__ == "__main__":
    run()
