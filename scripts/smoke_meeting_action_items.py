"""通过真实 Chromium UI 验证合成样例的候选确认、行动项维护与 Markdown 导出。

运行前安装浏览器冒烟依赖，并将 Playwright 指向已安装的 Chromium：
    export TMPDIR="${TMPDIR:-/tmp}"
    export UV_PROJECT_ENVIRONMENT="$TMPDIR/venv"
    export UV_CACHE_DIR="$TMPDIR/uv-cache"
    uv sync --locked --extra browser-smoke
    export PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright"
    uv run --locked python scripts/smoke_meeting_action_items.py

设置 MTS_ACTION_ITEMS_SMOKE_ARTIFACTS 可保留实际下载的 Markdown 和行动项截图。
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
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
EXAMPLE = ROOT / "examples" / "action_items" / "transcript.json"
SOURCE_SEGMENTS = json.loads(EXAMPLE.read_text(encoding="utf-8"))["segments"]
SOURCE_TEXT = SOURCE_SEGMENTS[0]["text"]
UNASSIGNED_TEXT = SOURCE_SEGMENTS[1]["text"]
INITIAL_ASSIGNEE = "参会者甲"
INITIAL_DUE_DATE = "2026-12-20"
CANDIDATE_TEXT = "提交预算方案并附上明细。"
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
    transcript = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    shutil.copyfile(RECORDING, meeting_dir / transcript["audio_source"])
    (meeting_dir / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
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
            && transcript.segments.length === expected.segments.length
            && expected.segments.every((segment, index) =>
              transcript.segments[index].text === segment.text
              && document.querySelector(
                `#segment-list .segment[data-index="${index}"] .segment-text`,
              )?.textContent === segment.text);
        }""",
        arg={"meeting_id": meeting_id, "segments": SOURCE_SEGMENTS},
        timeout=30_000,
    )
    page.wait_for_function("document.querySelector('#audio-player').readyState >= 1", timeout=30_000)


def create_from_selection(page: Page) -> dict[str, object]:
    selected_text = page.locator("#segment-list .segment-text").first.evaluate(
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
    verify_item_metadata(item)
    assert item["text"] == selected_text
    assert item["assignee"] == INITIAL_ASSIGNEE
    assert item["due_date"] == INITIAL_DUE_DATE
    assert item["status"] == "open"
    assert item["source_text"] == SOURCE_TEXT
    assert item["segment_text"] == SOURCE_TEXT
    assert item["segment_index"] == 0
    assert item["char_start"] == 0
    assert item["char_end"] == len(SOURCE_TEXT)
    assert item["speaker"] == SOURCE_SEGMENTS[0]["speaker"]
    assert item["start"] == 4.0 and item["end"] == 7.0
    return item


def verify_item_metadata(item: dict[str, object]) -> None:
    assert {
        "id",
        "text",
        "assignee",
        "due_date",
        "status",
        "source_text",
        "segment_text",
        "segment_index",
        "char_start",
        "char_end",
        "speaker",
        "start",
        "end",
        "created_at",
    } <= item.keys(), "行动项缺少完整字段。"
    assert isinstance(item["id"], str) and uuid.UUID(item["id"]).hex == item["id"]
    created_at = datetime.fromisoformat(str(item["created_at"]))
    assert created_at.utcoffset() == timezone.utc.utcoffset(created_at)
    assert abs((datetime.now(timezone.utc) - created_at).total_seconds()) < 300


def verify_unspecified_fields(row: Locator) -> None:
    owner = row.locator('[name="assignee"]')
    due_date = row.locator('[name="due_date"]')
    assert owner.input_value() == ""
    assert owner.get_attribute("placeholder") == "未指定"
    assert due_date.input_value() == ""
    assert due_date.locator("..").inner_text() == "截止日期（未指定）"


def wait_for_persisted_item(
    page: Page, meeting_id: str, item: dict[str, object], item_count: int = 1
) -> None:
    page.wait_for_function(
        """async expected => {
          const transcriptResponse = await fetch('/api/transcript');
          const itemsResponse = await fetch('/api/action-items?status=all');
          if (!transcriptResponse.ok || !itemsResponse.ok) return false;
          const transcript = await transcriptResponse.json();
          const items = (await itemsResponse.json()).items;
          const rows = document.querySelectorAll('#action-items-list .action-item');
          if (transcript.meeting_id !== expected.meeting_id
              || transcript.segments.length !== expected.segment_count
              || transcript.segments[expected.segment_index].text !== expected.segment_text
              || items.length !== expected.item_count || rows.length !== expected.item_count) {
            return false;
          }
          const saved = items.find(item => String(item.id) === expected.id);
          const row = [...rows].find(row => row.dataset.itemId === expected.id);
          return saved && row
            && saved.text === expected.text
            && saved.assignee === expected.assignee
            && saved.due_date === expected.due_date
            && saved.status === expected.status
            && saved.source_text === expected.source_text
            && saved.segment_text === expected.segment_text
            && saved.segment_index === expected.segment_index
            && saved.speaker === expected.speaker
            && saved.start === expected.start && saved.end === expected.end
            && saved.char_start === expected.char_start
            && saved.char_end === expected.char_end
            && saved.created_at === expected.created_at
            && row.querySelector('[name="text"]')?.value === expected.text
            && row.querySelector('[name="assignee"]')?.value === expected.assignee
            && row.querySelector('[name="due_date"]')?.value === expected.due_date
            && row.querySelector('[data-action-item-status]')?.checked === (expected.status === 'done');
        }""",
        arg={
            "meeting_id": meeting_id,
            "segment_count": len(SOURCE_SEGMENTS),
            "item_count": item_count,
            **item,
        },
        timeout=30_000,
    )
    page.wait_for_function("document.querySelector('#audio-player').readyState >= 1", timeout=30_000)
    if not item["assignee"] and not item["due_date"]:
        verify_unspecified_fields(
            page.locator(f'#action-items-list .action-item[data-item-id="{item["id"]}"]')
        )


def refresh_and_verify(
    page: Page, meeting_id: str, item: dict[str, object], item_count: int = 1
) -> None:
    page.reload(wait_until="networkidle")
    wait_for_persisted_item(page, meeting_id, item, item_count)


def verify_source_jump(page: Page, item: dict[str, object]) -> None:
    item_id = str(item["id"])
    source = page.locator(
        f'#action-items-list .action-item[data-item-id="{item_id}"] [data-action-item-seek]'
    )
    label = source.inner_text()
    start_seconds = int(float(item["start"]))
    timestamp = f"{start_seconds // 60:02}:{start_seconds % 60:02}"
    assert timestamp in label, f"行动项未显示来源时间戳：{label}"
    assert item["source_text"] in label, f"行动项未显示关联原文：{label}"
    assert item["speaker"] in label, f"行动项未显示来源发言人：{label}"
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
    assert page.locator("#playback-location-text").inner_text() == item["segment_text"]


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
    for field in (
        "id", "source_text", "segment_text", "segment_index", "speaker", "char_start", "char_end",
        "start", "end", "created_at", "status",
    ):
        assert edited[field] == item[field], f"编辑后来源或元数据发生变化：{field}"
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
    assert done == {**item, "status": "done"}, "完成状态更新应保留所有其他字段。"
    return done


def confirm_candidates(page: Page, existing: dict[str, object]) -> list[dict[str, object]]:
    page.locator("#action-items-suggest").click()
    page.wait_for_function(
        "document.querySelectorAll('#action-item-candidates-list .action-item-candidate').length === 2",
        timeout=30_000,
    )
    candidates = page.locator("#action-item-candidates-list .action-item-candidate")
    for candidate_index, segment in enumerate(SOURCE_SEGMENTS):
        candidate = candidates.nth(candidate_index)
        assert candidate.locator('[name="text"]').input_value() == segment["text"]
        owner = INITIAL_ASSIGNEE if candidate_index == 0 else ""
        due_date = INITIAL_DUE_DATE if candidate_index == 0 else ""
        assert candidate.locator('[name="assignee"]').input_value() == owner
        assert candidate.locator('[name="due_date"]').input_value() == due_date
        if not owner and not due_date:
            verify_unspecified_fields(candidate)
        source = candidate.locator(".action-item-candidate-source").inner_text()
        assert segment["text"] in source and segment["speaker"] in source
        candidate.locator("[data-candidate-selected]").check()
    candidates.first.locator('[name="text"]').fill(CANDIDATE_TEXT)
    items = page.evaluate(
        """async () => (await (await fetch('/api/action-items?status=all')).json()).items"""
    )
    assert items == [existing], "生成候选不应自动保存行动项。"
    assert page.locator("#action-items-list .action-item").count() == 1

    page.locator("#action-item-candidates-add").click()
    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === 3",
        timeout=30_000,
    )
    items = page.evaluate(
        """async () => (await (await fetch('/api/action-items?status=all')).json()).items"""
    )
    assert len(items) == 3 and items[0] == existing, "确认候选不应修改已有行动项。"
    generated = items[1:]
    assert len({item["id"] for item in items}) == len(items), "行动项标识应唯一。"
    for candidate_index, item in enumerate(generated):
        verify_item_metadata(item)
        segment = SOURCE_SEGMENTS[candidate_index]
        assert item["text"] == (CANDIDATE_TEXT if candidate_index == 0 else UNASSIGNED_TEXT)
        assert item["assignee"] == (INITIAL_ASSIGNEE if candidate_index == 0 else "")
        assert item["due_date"] == (INITIAL_DUE_DATE if candidate_index == 0 else "")
        assert item["status"] == "open"
        assert item["source_text"] == item["segment_text"] == segment["text"]
        assert item["segment_index"] == candidate_index
        assert item["char_start"] == 0 and item["char_end"] == len(segment["text"])
        assert item["speaker"] == segment["speaker"]
        assert item["start"] == segment["start"] and item["end"] == segment["end"]
    return generated


def verify_markdown_download(page: Page, download_dir: Path, items: list[dict[str, object]]) -> Path:
    with page.expect_download(timeout=30_000) as download_info:
        page.locator("#action-items-export-markdown").click()
    download = download_info.value
    assert download.suggested_filename == "会议行动项.md"
    export_path = download_dir / download.suggested_filename
    download.save_as(export_path)
    markdown = export_path.read_text(encoding="utf-8")
    assert markdown.startswith("# 会议行动项\n\n"), "导出文件没有简体中文标题。"
    assert markdown.count("\n- [") == len(items), "导出行动项数量不正确。"
    for item in items:
        checked = "x" if item["status"] == "done" else " "
        assert f"- [{checked}] {item['text']}\n" in markdown
        owner = item["assignee"] or "未指定"
        due_date = item["due_date"] or "未指定"
        assert f"负责人：{owner}；截止日期：{due_date}；原文：{item['speaker']}" in markdown
        assert f"转写片段 {item['segment_index'] + 1}：{item['source_text']}\n" in markdown
    assert "00:00:04–00:00:07" in markdown
    assert "00:00:08–00:00:10" in markdown
    page.locator("#action-items-copy-markdown").click()
    page.wait_for_function(
        "document.querySelector('#action-items-export-status').textContent"
        ".includes('当前筛选的行动项已复制为 Markdown')",
        timeout=30_000,
    )
    copied_markdown = page.evaluate("() => navigator.clipboard.readText()")
    assert copied_markdown == markdown, "复制的 Markdown 与实际下载内容不一致。"
    return export_path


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

    artifact_value = os.environ.get("MTS_ACTION_ITEMS_SMOKE_ARTIFACTS")
    artifact_dir = Path(artifact_value).expanduser().resolve() if artifact_value else None
    if artifact_dir is not None:
        artifact_dir.mkdir(parents=True, exist_ok=True)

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
            context = browser.new_context(
                accept_downloads=True, permissions=["clipboard-read", "clipboard-write"]
            )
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
                print("通过：点击会议搜索结果打开会议详情，读取本地 transcript.json 的 2 段转录。")

                item = create_from_selection(page)
                refresh_and_verify(page, meeting_id, item)
                verify_source_jump(page, item)

                edited = edit_item(page, item)
                completed = mark_done(page, edited)
                refresh_and_verify(page, meeting_id, completed)
                verify_source_jump(page, completed)
                print("通过：选区创建行动项，编辑事项/负责人/截止日期，标记完成并刷新验证持久化。")

                generated = confirm_candidates(page, completed)
                print("通过：从转录生成 2 条候选，确认前不保存；缺失负责人和日期的候选显示“未指定”。")
                items = [completed, *generated]
                refresh_and_verify(page, meeting_id, completed, len(items))
                for candidate in generated:
                    wait_for_persisted_item(page, meeting_id, candidate, len(items))
                    verify_source_jump(page, candidate)
                print("通过：确认后共 3 条行动项；刷新后缺失字段仍显示“未指定”，不臆造负责人或日期。")
                print("通过：精确高亮两段来源原文，播放器分别跳转至 00:04 和 00:08。")
                download_path = verify_markdown_download(page, artifact_dir or temp_dir, items)
                print(f"通过：下载并复制 {download_path.name}，核对事项、状态、原文和起止时间戳。")
                print("下载内容：\n" + download_path.read_text(encoding="utf-8"))
                if artifact_dir is not None:
                    page.locator(".action-items-panel").screenshot(
                        path=str(artifact_dir / "action-items.png")
                    )

                persisted_path = data_dir / "meetings" / meeting_id / "action_items.json"
                persisted = json.loads(persisted_path.read_text(encoding="utf-8"))
                assert persisted == items, "持久化行动项与 UI/API 返回内容不一致。"
                if browser_errors:
                    raise AssertionError(
                        "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                        + "\n".join(browser_errors)
                    )
                print("通过：磁盘 action_items.json 与 UI/API 一致；浏览器异常和 HTTP 5xx 均为 0。")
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
        "编辑内容/负责人/日期、标记完成、从本地转写生成并确认候选、缺失字段不臆造、"
        "原文音频定位及简体中文 Markdown 下载与剪贴板内容。"
    )


if __name__ == "__main__":
    run()
