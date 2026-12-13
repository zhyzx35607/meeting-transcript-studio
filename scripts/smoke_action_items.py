"""通过真实浏览器验证真实录音生成、编辑、回听和导出行动项。

脚本会上传原创 WAV 录音并调用真实转写模型，不使用预置转写稿或模拟接口。
运行前安装浏览器冒烟依赖并准备 Chromium：
    uv sync --extra browser-smoke
    uv run playwright install chromium
    uv run python scripts/smoke_action_items.py
"""

from __future__ import annotations

import csv
import io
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
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECORDING = ROOT / "tests" / "fixtures" / "search-and-correction.wav"
RECORDING = Path(os.environ.get("MTS_SMOKE_AUDIO", str(DEFAULT_RECORDING))).expanduser()
EXPECTED_TRANSCRIPT_TEXT = os.environ.get(
    "MTS_SMOKE_EXPECTED_TEXT",
    "" if os.environ.get("MTS_SMOKE_AUDIO") else "Orion will launch in April",
)
SMOKE_ASSIGNEE = "行动项冒烟负责人"
EDITED_ASSIGNEE = "会议行动项验证人"
EDITED_TEXT_PREFIX = "已核对并跟进："
SMOKE_DUE_DATE = "2027-04-30"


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
        """() => document.querySelectorAll('#segment-list .segment').length > 0
          || document.querySelector('#status').classList.contains('error')""",
        timeout=900_000,
    )
    status = page.locator("#status")
    if status.evaluate("element => element.classList.contains('error')"):
        raise RuntimeError(f"真实音频转写失败：{status.inner_text()}")
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=30_000,
    )


def add_generated_candidate(page: Page, base_url: str) -> dict[str, object]:
    page.locator("#action-items-suggest").click()
    page.wait_for_function(
        "document.querySelectorAll('#action-item-candidates-list .action-item-candidate').length > 0",
        timeout=30_000,
    )
    candidates = page.locator("#action-item-candidates-list .action-item-candidate")
    for index in range(1, candidates.count()):
        candidates.nth(index).locator("[data-candidate-selected]").uncheck()

    chosen = candidates.first
    task_text = chosen.locator('[name="text"]').input_value().strip()
    assert task_text, "生成的行动项候选没有内容。"
    chosen.locator('[name="assignee"]').fill(SMOKE_ASSIGNEE)
    chosen.locator('[name="due_date"]').fill("2027-04-29")
    chosen.locator("[data-candidate-selected]").check()
    candidate_source = chosen.locator(".action-item-candidate-source").inner_text()
    page.locator("#action-item-candidates-add").click()
    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === 1",
        timeout=30_000,
    )

    created = action_items(base_url)
    assert len(created) == 1, f"应只添加选中的候选，实际为 {len(created)} 条。"
    item = created[0]
    assert item["text"] == task_text
    assert item["assignee"] == SMOKE_ASSIGNEE
    assert item["due_date"] == "2027-04-29"
    assert item["source_text"]
    assert str(item["source_text"]) in candidate_source
    return item


def edit_saved_assignee(page: Page, base_url: str, item: dict[str, object]) -> dict[str, object]:
    row = page.locator("#action-items-list .action-item").filter(has_text=str(item["text"]))
    edited_text = f"{EDITED_TEXT_PREFIX}{item['text']}"
    row.locator('[name="text"]').fill(edited_text)
    row.locator('[name="assignee"]').fill(EDITED_ASSIGNEE)
    row.locator('[name="due_date"]').fill(SMOKE_DUE_DATE)
    row.locator("[data-action-item-save]").click()
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/action-items?status=all');
          const data = await response.json();
          return data.items.length === 1
            && data.items[0].text === expected.text
            && data.items[0].assignee === expected.assignee
            && data.items[0].due_date === expected.due_date;
        }""",
        arg={
            "text": edited_text,
            "assignee": EDITED_ASSIGNEE,
            "due_date": SMOKE_DUE_DATE,
        },
        timeout=30_000,
    )
    edited = action_items(base_url)[0]
    assert edited["text"] == edited_text
    assert edited["assignee"] == EDITED_ASSIGNEE
    assert edited["due_date"] == SMOKE_DUE_DATE
    return edited


def verify_action_item_filters(page: Page, item: dict[str, object]) -> None:
    page.locator("#action-items-filter").select_option("open")
    page.locator("#action-items-assignee-filter").select_option(EDITED_ASSIGNEE)
    page.locator("#action-items-due-date-filter").fill(SMOKE_DUE_DATE)
    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === 1",
        timeout=30_000,
    )
    row = page.locator("#action-items-list .action-item")
    assert str(item["text"]) in row.locator('[name="text"]').input_value()
    assert row.locator('[name="assignee"]').input_value() == EDITED_ASSIGNEE
    assert row.locator('[name="due_date"]').input_value() == SMOKE_DUE_DATE

    page.locator("#action-items-filter").select_option("all")
    page.locator("#action-items-assignee-filter").select_option("all")
    page.locator("#action-items-due-date-filter").fill("")
    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === 1",
        timeout=30_000,
    )


def click_source_and_verify_audio(page: Page, item: dict[str, object]) -> None:
    row = page.locator("#action-items-list .action-item").filter(has_text=str(item["text"]))
    row.locator("[data-action-item-seek]").click()
    page.wait_for_function(
        """expected => {
          const player = document.querySelector('#audio-player');
          return Math.abs(player.currentTime - expected) < 1
            && !player.paused
            && !document.querySelector('#playback-location').hidden;
        }""",
        arg=float(item["start"]),
        timeout=15_000,
    )
    actual = page.locator("#audio-player").evaluate("player => player.currentTime")
    assert abs(actual - float(item["start"])) < 1, (
        f"行动项未跳转到对应录音位置：{actual} != {item['start']}"
    )
    assert page.locator("#playback-location-text").inner_text() == item["source_text"]


def mark_item_done(page: Page, base_url: str, item: dict[str, object]) -> dict[str, object]:
    row = page.locator("#action-items-list .action-item").filter(has_text=str(item["text"]))
    row.locator("[data-action-item-status]").check()
    page.wait_for_function(
        """async () => {
          const response = await fetch('/api/action-items?status=all');
          const data = await response.json();
          return data.items.length === 1 && data.items[0].status === 'done';
        }""",
        timeout=30_000,
    )
    row = page.locator("#action-items-list .action-item").filter(has_text=str(item["text"]))
    assert "is-done" in row.get_attribute("class").split()
    assert row.locator('[name="text"]').evaluate(
        "element => getComputedStyle(element).textDecorationLine.includes('line-through')"
    )
    return action_items(base_url)[0]


def verify_markdown_export(page: Page, download_dir: Path, item: dict[str, object]) -> None:
    with page.expect_download(timeout=30_000) as event:
        page.locator("#action-items-export-markdown").click()
    markdown_path = download_dir / "meeting-action-items.md"
    event.value.save_as(markdown_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    assert str(item["text"]) in markdown
    assert f"负责人：{EDITED_ASSIGNEE}" in markdown
    assert f"截止日期：{SMOKE_DUE_DATE}" in markdown
    assert "状态：已完成" in markdown
    assert str(item["source_text"]) in markdown
    total_seconds = round(float(item["start"]))
    hours, remainder = divmod(total_seconds, 3_600)
    minutes, seconds = divmod(remainder, 60)
    assert f"{hours:02}:{minutes:02}:{seconds:02}" in markdown

    with page.expect_download(timeout=30_000) as event:
        page.locator("#action-items-export-csv").click()
    csv_path = download_dir / "meeting-action-items.csv"
    event.value.save_as(csv_path)
    rows = list(csv.DictReader(io.StringIO(csv_path.read_text(encoding="utf-8-sig"))))
    assert len(rows) == 1
    assert rows[0]["负责人"] == EDITED_ASSIGNEE
    assert rows[0]["截止日期"] == SMOKE_DUE_DATE
    assert rows[0]["状态"] == "已完成"
    assert rows[0]["行动项"] == item["text"]
    total_seconds = round(float(item["start"]))
    hours, remainder = divmod(total_seconds, 3_600)
    minutes, seconds = divmod(remainder, 60)
    assert rows[0]["开始时间"] == f"{hours:02}:{minutes:02}:{seconds:02}"
    total_seconds = round(float(item["end"]))
    hours, remainder = divmod(total_seconds, 3_600)
    minutes, seconds = divmod(remainder, 60)
    assert rows[0]["结束时间"] == f"{hours:02}:{minutes:02}:{seconds:02}"
    assert rows[0]["转写片段"] == str(int(item["segment_index"]) + 1)
    assert rows[0]["原文片段"] == item["source_text"]


def delete_item(page: Page, base_url: str, item: dict[str, object]) -> None:
    row = page.locator("#action-items-list .action-item").filter(has_text=str(item["text"]))
    row.locator("[data-action-item-delete]").click()
    page.wait_for_function(
        """async () => {
          const response = await fetch('/api/action-items?status=all');
          const data = await response.json();
          return data.items.length === 0;
        }""",
        timeout=30_000,
    )
    assert action_items(base_url) == []


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到原创冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 并执行 `uv run playwright install chromium`。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-action-items-smoke-") as temporary:
        temp_dir = Path(temporary)
        environment = os.environ.copy()
        environment["TMPDIR"] = str(temp_dir)
        environment["MTS_DATA_DIR"] = str(temp_dir / "meeting-data")
        environment.setdefault("MTS_MODEL_CACHE", str(temp_dir / "models"))
        environment.setdefault("MTS_LANGUAGE", "en")
        environment["MTS_MODEL"] = environment.get("MTS_MODEL", "tiny.en")
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            browser_errors: list[str] = []
            page.on("console", lambda message: browser_errors.append(message.text)
                    if message.type == "error" else None)
            page.on("pageerror", lambda error: browser_errors.append(str(error)))
            page.on("response", lambda response: browser_errors.append(
                f"HTTP {response.status}: {response.url}"
            ) if response.status >= 500 else None)
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.locator("#file-input").set_input_files(RECORDING)
                wait_for_transcription(page)

                record = transcript_record(base_url)
                segments = record["segments"]
                recognized = " ".join(str(segment["text"]) for segment in segments)
                assert segments, "真实音频未生成任何转写片段。"
                if EXPECTED_TRANSCRIPT_TEXT:
                    assert EXPECTED_TRANSCRIPT_TEXT.casefold() in recognized.casefold(), (
                        f"真实转写未包含预期原话：{recognized}"
                    )

                item = add_generated_candidate(page, base_url)
                assert 0 <= int(item["segment_index"]) < len(segments)
                source_segment = segments[int(item["segment_index"])]
                assert item["source_text"] in source_segment["text"]
                assert item["start"] == source_segment["start"]
                assert item["end"] == source_segment["end"]

                item = edit_saved_assignee(page, base_url, item)
                verify_action_item_filters(page, item)
                click_source_and_verify_audio(page, item)
                item = mark_item_done(page, base_url, item)
                verify_markdown_export(page, downloads, item)
                delete_item(page, base_url, item)
                assert browser_errors == [], f"浏览器控制台或服务响应异常：{browser_errors}"
                result = {
                    "segments": len(segments),
                    "item": str(item["text"]),
                    "assignee": str(item["assignee"]),
                    "due_date": str(item["due_date"]),
                    "source": str(item["source_text"]),
                    "start": float(item["start"]),
                    "end": float(item["end"]),
                }
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print(f"真实录音：{RECORDING.name}；转写片段：{result['segments']} 段。")
    print(
        f"实际行动项：{result['item']}；负责人：{result['assignee']}；"
        f"截止日期：{result['due_date']}。"
    )
    print(
        f"原文定位：{result['source']}；时间段：{result['start']:.2f}–"
        f"{result['end']:.2f} 秒；已跳转并播放对应录音。"
    )
    print("已验证：筛选、标记完成、Markdown/CSV 含事项与来源上下文、删除。")


if __name__ == "__main__":
    run()
