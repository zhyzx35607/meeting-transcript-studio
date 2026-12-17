"""通过真实 Chromium UI 冒烟验证会议行动项的创建、编辑、持久化与原文定位。

运行前安装浏览器冒烟依赖，并将 Playwright 指向已安装的 Chromium：
    uv sync --extra browser-smoke
    export PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright"
    uv run python scripts/smoke_meeting_action_items.py
"""

from __future__ import annotations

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
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
SOURCE_TEXT = "参会者甲负责在2026年12月20日前提交预算方案。"
INITIAL_ASSIGNEE = "参会者甲"
INITIAL_DUE_DATE = "2026-12-20"
EDITED_TEXT = "提交修订后的预算方案。"
EDITED_ASSIGNEE = "会议行动项验证人"
EDITED_DUE_DATE = "2026-12-21"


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


def prepare_offline_meeting(data_dir: Path) -> str:
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(RECORDING, meeting_dir / audio_name)
    transcript = {
        "segments": [
            {"start": 4.0, "end": 7.0, "text": SOURCE_TEXT, "speaker": "脱敏发言人甲"}
        ],
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": ["脱敏发言人甲"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": 11.0,
        "meeting_name": "会议行动项离线冒烟",
        "meeting_date": "2026-12-14",
        "minutes_summary": "",
    }
    (meeting_dir / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meeting_id


def open_saved_meeting(page: Page, meeting_id: str) -> None:
    page.wait_for_function(
        """expected => [...document.querySelector('#meeting-search-meeting').options]
          .some(option => option.value === expected)""",
        arg=meeting_id,
        timeout=30_000,
    )
    page.locator("#meeting-search-query").fill(SOURCE_TEXT)
    page.wait_for_function(
        "document.querySelectorAll('#meeting-search-results .meeting-search-result').length === 1",
        timeout=30_000,
    )
    page.locator("#meeting-search-results .meeting-search-result").click()
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/transcript');
          if (!response.ok) return false;
          const transcript = await response.json();
          return transcript.meeting_id === expected.meeting_id
            && transcript.segments.length === 1
            && transcript.segments[0].text === expected.text
            && document.querySelector('#segment-list .segment-text')?.textContent === expected.text;
        }""",
        arg={"meeting_id": meeting_id, "text": SOURCE_TEXT},
        timeout=30_000,
    )
    page.wait_for_function("document.querySelector('#audio-player').readyState >= 1", timeout=30_000)


def create_from_selection(page: Page) -> dict[str, object]:
    selected_text = page.locator("#segment-list .segment-text").evaluate(
        """button => {
          const range = document.createRange();
          range.selectNodeContents(button);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          return selection.toString();
        }"""
    )
    assert selected_text == SOURCE_TEXT, f"未能在转写原文中选中目标文字：{selected_text!r}"
    segment = page.locator("#segment-list .segment").first
    segment.locator('button[data-action="add-action-item"]').click()
    form = segment.locator(".action-item-form")
    form.locator('[name="text"]').fill(selected_text)
    form.locator('[name="assignee"]').fill(INITIAL_ASSIGNEE)
    form.locator('[name="due_date"]').fill(INITIAL_DUE_DATE)
    form.locator('[data-action="save-action-item"]').click()

    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === 1",
        timeout=30_000,
    )
    items = page.evaluate(
        """async () => {
          const response = await fetch('/api/action-items?status=all');
          if (!response.ok) throw new Error(`读取行动项失败：HTTP ${response.status}`);
          return (await response.json()).items;
        }"""
    )
    assert len(items) == 1, f"应创建 1 条行动项，实际为 {len(items)} 条。"
    item = items[0]
    assert item["text"] == selected_text
    assert item["assignee"] == INITIAL_ASSIGNEE
    assert item["due_date"] == INITIAL_DUE_DATE
    assert item["status"] == "open"
    assert item["source_text"] == SOURCE_TEXT
    assert item["segment_text"] == SOURCE_TEXT
    assert item["segment_index"] == 0
    assert item["char_start"] == 0
    assert item["char_end"] == len(SOURCE_TEXT)
    assert item["start"] == 4.0 and item["end"] == 7.0
    return item


def wait_for_persisted_item(page: Page, meeting_id: str, item: dict[str, object]) -> None:
    page.wait_for_function(
        """async expected => {
          const transcriptResponse = await fetch('/api/transcript');
          const itemsResponse = await fetch('/api/action-items?status=all');
          if (!transcriptResponse.ok || !itemsResponse.ok) return false;
          const transcript = await transcriptResponse.json();
          const items = (await itemsResponse.json()).items;
          const rows = document.querySelectorAll('#action-items-list .action-item');
          if (transcript.meeting_id !== expected.meeting_id
              || transcript.segments.length !== 1
              || transcript.segments[0].text !== expected.source_text
              || items.length !== 1 || rows.length !== 1) return false;
          const saved = items[0];
          const row = rows[0];
          return String(saved.id) === expected.id
            && saved.text === expected.text
            && saved.assignee === expected.assignee
            && saved.due_date === expected.due_date
            && saved.status === expected.status
            && saved.source_text === expected.source_text
            && saved.char_start === expected.char_start
            && saved.char_end === expected.char_end
            && row.querySelector('[name="text"]')?.value === expected.text
            && row.querySelector('[name="assignee"]')?.value === expected.assignee
            && row.querySelector('[name="due_date"]')?.value === expected.due_date
            && row.querySelector('[data-action-item-status]')?.checked === (expected.status === 'done');
        }""",
        arg={"meeting_id": meeting_id, **item},
        timeout=30_000,
    )
    page.wait_for_function("document.querySelector('#audio-player').readyState >= 1", timeout=30_000)


def refresh_and_verify(page: Page, meeting_id: str, item: dict[str, object]) -> None:
    page.reload(wait_until="networkidle")
    wait_for_persisted_item(page, meeting_id, item)


def verify_source_jump(page: Page, item: dict[str, object]) -> None:
    item_id = str(item["id"])
    source = page.locator(
        f'#action-items-list .action-item[data-item-id="{item_id}"] [data-action-item-seek]'
    )
    label = source.inner_text()
    assert "00:04" in label, f"行动项未显示来源时间戳：{label}"
    assert SOURCE_TEXT in label, f"行动项未显示关联原文：{label}"
    page.evaluate(
        """() => {
          const player = document.querySelector('#audio-player');
          window.__actionItemSeekTimes = [];
          player.addEventListener('seeked', () => {
            window.__actionItemSeekTimes.push(player.currentTime);
          }, { once: true });
        }"""
    )
    source.click()
    source_highlight = page.locator(
        f'#segment-list [data-index="{item["segment_index"]}"] '
        ".segment-text mark.action-item-source-highlight"
    )
    source_highlight.wait_for(state="visible", timeout=5_000)
    assert source_highlight.inner_text() == item["source_text"], (
        f"行动项未精确定位到关联原文：{source_highlight.inner_text()} != {item['source_text']}"
    )
    page.wait_for_function(
        "() => window.__actionItemSeekTimes?.length > 0",
        timeout=15_000,
    )
    seek_times = page.evaluate("() => window.__actionItemSeekTimes")
    assert abs(float(seek_times[0]) - float(item["start"])) < 1, (
        f"行动项未跳转到对应录音位置：{seek_times[0]} != {item['start']}"
    )
    page.locator("#audio-player").evaluate("player => player.pause()")
    assert page.locator("#playback-location").is_visible(), "跳转后未显示对应转写位置。"
    assert page.locator("#playback-location-text").inner_text() == SOURCE_TEXT


def edit_item(page: Page, item: dict[str, object]) -> dict[str, object]:
    row = page.locator(f'#action-items-list .action-item[data-item-id="{item["id"]}"]')
    row.locator('[name="text"]').fill(EDITED_TEXT)
    row.locator('[name="assignee"]').fill(EDITED_ASSIGNEE)
    row.locator('[name="due_date"]').fill(EDITED_DUE_DATE)
    row.locator("[data-action-item-save]").click()
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/action-items?status=all');
          if (!response.ok) return false;
          const items = (await response.json()).items;
          return items.length === 1 && items[0].text === expected.text
            && items[0].assignee === expected.assignee
            && items[0].due_date === expected.due_date;
        }""",
        arg={"text": EDITED_TEXT, "assignee": EDITED_ASSIGNEE, "due_date": EDITED_DUE_DATE},
        timeout=30_000,
    )
    edited = page.evaluate(
        """async () => (await (await fetch('/api/action-items?status=all')).json()).items[0]"""
    )
    for field in ("id", "source_text", "segment_index", "char_start", "char_end", "start", "end"):
        assert edited[field] == item[field], f"编辑后原文锚点字段发生变化：{field}"
    assert edited["text"] == EDITED_TEXT
    assert edited["assignee"] == EDITED_ASSIGNEE
    assert edited["due_date"] == EDITED_DUE_DATE
    return edited


def mark_done(page: Page, item: dict[str, object]) -> dict[str, object]:
    row = page.locator(f'#action-items-list .action-item[data-item-id="{item["id"]}"]')
    row.locator("[data-action-item-status]").check()
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/action-items?status=all');
          if (!response.ok) return false;
          const items = (await response.json()).items;
          const row = document.querySelector(
            `#action-items-list .action-item[data-item-id="${expected.id}"]`,
          );
          return items.length === 1 && items[0].status === 'done'
            && row?.classList.contains('is-done')
            && row.querySelector('[data-action-item-status]')?.checked === true;
        }""",
        arg={"id": str(item["id"])},
        timeout=30_000,
    )
    done = page.evaluate(
        """async () => (await (await fetch('/api/action-items?status=all')).json()).items[0]"""
    )
    assert done["text"] == item["text"]
    assert done["assignee"] == item["assignee"]
    assert done["due_date"] == item["due_date"]
    assert done["status"] == "done"
    assert done["source_text"] == item["source_text"]
    return done


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke`，并将 "
            "PLAYWRIGHT_BROWSERS_PATH 指向已安装的 Chromium 浏览器目录。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-action-item-ui-smoke-") as temporary:
        temp_dir = Path(temporary)
        environment = os.environ.copy()
        environment["TMPDIR"] = str(temp_dir)
        data_dir = temp_dir / "meeting-data"
        environment["MTS_DATA_DIR"] = str(data_dir)
        meeting_id = prepare_offline_meeting(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        app: subprocess.Popen[bytes] | None = None

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(30_000)
            browser_errors: list[str] = []
            page.on(
                "console",
                lambda message: browser_errors.append(f"console.error: {message.text}")
                if message.type == "error"
                else None,
            )
            page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
            page.on(
                "response",
                lambda response: browser_errors.append(f"HTTP {response.status}: {response.url}")
                if response.status >= 500
                else None,
            )
            try:
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                open_saved_meeting(page, meeting_id)

                item = create_from_selection(page)
                refresh_and_verify(page, meeting_id, item)
                verify_source_jump(page, item)

                edited = edit_item(page, item)
                completed = mark_done(page, edited)
                refresh_and_verify(page, meeting_id, completed)
                verify_source_jump(page, completed)

                persisted_path = data_dir / "meetings" / meeting_id / "action_items.json"
                persisted = json.loads(persisted_path.read_text(encoding="utf-8"))
                assert persisted == [completed], "持久化行动项与 UI/API 返回内容不一致。"
                if browser_errors:
                    raise AssertionError(
                        "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                        + "\n".join(browser_errors)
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

    print(
        "通过：真实 Chromium UI 选区创建含负责人和截止日的行动项、刷新持久化、"
        "编辑内容/负责人/日期、标记完成及原文音频定位。"
    )


if __name__ == "__main__":
    run()
