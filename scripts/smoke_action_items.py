"""通过真实浏览器验证行动项生成、修改、回听和 Markdown 导出。

默认模式使用脱敏预置转写稿，通过真实 Chromium 页面和 WAV 播放器验证完整流程；
--online 会上传原创 WAV 录音并调用真实转写模型。
运行前安装浏览器冒烟依赖，并将 Playwright 指向已安装的 Chromium：
    uv sync --extra browser-smoke
    export PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright"
    uv run python scripts/smoke_action_items.py [--online]
"""

from __future__ import annotations

import argparse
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
RECORDING = ROOT / "tests" / "fixtures" / "search-and-correction.wav"
OFFLINE_RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
SMOKE_ASSIGNEE = "行动项冒烟负责人"
EDITED_ASSIGNEE = "会议行动项验证人"
EDITED_DUE_DATE = "2026-12-22"
OFFLINE_ACTION_TEXT = "参会者甲负责在2026年12月20日前提交预算方案。"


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


def transcript_record(page: Page) -> dict[str, object]:
    return page.evaluate(
        """async () => {
          const response = await fetch('/api/transcript');
          if (!response.ok) throw new Error(`读取会议转写失败：HTTP ${response.status}`);
          return response.json();
        }"""
    )


def action_items(page: Page) -> list[dict[str, object]]:
    return page.evaluate(
        """async () => {
          const response = await fetch('/api/action-items?status=all');
          if (!response.ok) throw new Error(`读取行动项失败：HTTP ${response.status}`);
          return (await response.json()).items;
        }"""
    )


def display_timestamp(seconds: object) -> str:
    total_seconds = int(float(seconds))
    minutes, remaining_seconds = divmod(total_seconds, 60)
    return f"{minutes:02}:{remaining_seconds:02}"


def prepare_offline_meeting(data_dir: Path) -> str:
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(OFFLINE_RECORDING, meeting_dir / audio_name)
    transcript = {
        "segments": [
            {
                "start": 4.0,
                "end": 7.0,
                "text": OFFLINE_ACTION_TEXT,
                "speaker": "脱敏发言人甲",
            }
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
        "meeting_name": "行动项脱敏离线冒烟",
        "meeting_date": "2026-12-14",
        "minutes_summary": "",
    }
    (meeting_dir / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meeting_id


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


def open_saved_meeting_from_search(
    page: Page, meeting_id: str, evidence_dir: Path | None = None
) -> list[dict[str, str]]:
    steps = [{"action": "打开会议工作台", "result": "首页已加载"}]
    page.wait_for_function(
        """expected => [...document.querySelector('#meeting-search-meeting').options]
          .some(option => option.value === expected)""",
        arg=meeting_id,
        timeout=30_000,
    )
    steps.append({"action": "确认目标会议可检索", "result": "目标会议已出现在会议列表"})
    page.locator("#meeting-search-query").fill(OFFLINE_ACTION_TEXT)
    page.wait_for_function(
        "document.querySelectorAll('#meeting-search-results .meeting-search-result').length === 1",
        timeout=30_000,
    )
    result_count = page.locator("#meeting-search-results .meeting-search-result").count()
    if evidence_dir is not None:
        page.screenshot(path=evidence_dir / "search-result.png", full_page=True)
    steps.append(
        {
            "action": "输入脱敏转写内容并检索",
            "result": f"显示 {result_count} 条匹配结果",
        }
    )
    page.locator("#meeting-search-results .meeting-search-result").click()
    page.wait_for_function(
        """async expected => {
          if (document.querySelector('#meeting-search-meeting').value !== expected.meeting_id) return false;
          const response = await fetch('/api/transcript');
          const transcript = await response.json();
          return transcript.meeting_id === expected.meeting_id
            && transcript.segments.length === 1
            && transcript.segments[0].text === expected.text;
        }""",
        arg={"meeting_id": meeting_id, "text": OFFLINE_ACTION_TEXT},
        timeout=30_000,
    )
    page.wait_for_function(
        """expected => {
          const rows = [...document.querySelectorAll('#segment-list .segment')];
          return rows.length === 1
            && rows[0].querySelector('.segment-text')?.textContent === expected;
        }""",
        arg=OFFLINE_ACTION_TEXT,
        timeout=30_000,
    )
    if evidence_dir is not None:
        page.screenshot(path=evidence_dir / "meeting-opened.png", full_page=True)
    steps.append(
        {
            "action": "点击搜索结果打开会议",
            "result": f"会议 {meeting_id} 已打开，正文与片段列表匹配",
        }
    )
    return steps


def add_generated_candidate(page: Page) -> dict[str, object]:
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
    chosen.locator("[data-candidate-selected]").check()
    candidate_source = chosen.locator(".action-item-candidate-source").inner_text()
    page.locator("#action-item-candidates-add").click()
    page.wait_for_function(
        "document.querySelectorAll('#action-items-list .action-item').length === 1",
        timeout=30_000,
    )

    created = action_items(page)
    assert len(created) == 1, f"应只添加选中的候选，实际为 {len(created)} 条。"
    item = created[0]
    assert item["text"] == task_text
    assert item["assignee"] == SMOKE_ASSIGNEE
    assert item["source_text"]
    assert str(item["source_text"]) in candidate_source
    return item


def edit_saved_assignee(page: Page, item: dict[str, object]) -> dict[str, object]:
    row = page.locator("#action-items-list .action-item").filter(has_text=str(item["text"]))
    row.locator('[name="assignee"]').fill(EDITED_ASSIGNEE)
    row.locator('[name="due_date"]').fill(EDITED_DUE_DATE)
    row.locator("[data-action-item-save]").click()
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/action-items?status=all');
          const data = await response.json();
          return data.items.length === 1
            && data.items[0].assignee === expected.assignee
            && data.items[0].due_date === expected.due_date;
        }""",
        arg={"assignee": EDITED_ASSIGNEE, "due_date": EDITED_DUE_DATE},
        timeout=30_000,
    )
    edited = action_items(page)[0]
    assert edited["assignee"] == EDITED_ASSIGNEE
    assert edited["due_date"] == EDITED_DUE_DATE
    return edited


def mark_item_done(page: Page, item: dict[str, object]) -> dict[str, object]:
    """通过行动项复选框标记完成，并确认状态已写入服务端。"""
    item_id = str(item["id"])
    row = page.locator(f'#action-items-list .action-item[data-item-id="{item_id}"]')
    checkbox = row.locator("[data-action-item-status]")
    if not checkbox.is_checked():
        checkbox.check()
    page.wait_for_function(
        """expected => {
          const row = document.querySelector(
            `#action-items-list .action-item[data-item-id="${expected}"]`,
          );
          return row?.classList.contains('is-done')
            && row.querySelector('[data-action-item-status]')?.checked === true;
        }""",
        arg=item_id,
        timeout=30_000,
    )
    assert row.locator("textarea[name='text']").evaluate(
        "element => getComputedStyle(element).textDecorationLine"
    ) == "line-through", "完成状态没有在行动项内容上显示划线。"
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/action-items?status=all');
          const data = await response.json();
          return data.items.length === 1
            && String(data.items[0].id) === expected
            && data.items[0].status === 'done';
        }""",
        arg=item_id,
        timeout=30_000,
    )
    updated = action_items(page)
    assert len(updated) == 1
    completed = updated[0]
    assert str(completed["id"]) == item_id
    assert completed["status"] == "done"
    for field in ("text", "assignee", "due_date", "source_text", "segment_index", "start", "end"):
        assert completed[field] == item[field], f"标记完成后行动项字段发生变化：{field}"
    return completed


def click_source_and_verify_audio(page: Page, item: dict[str, object]) -> None:
    row = page.locator(
        f'#action-items-list .action-item[data-item-id="{item["id"]!s}"]'
    )
    source_label = row.locator("[data-action-item-seek]").inner_text()
    assert display_timestamp(item["start"]) in source_label, (
        f"行动项没有显示来源时间戳 {item['start']}：{source_label}"
    )
    assert str(item["source_text"]) in source_label, (
        f"行动项没有显示关联原文：{source_label}"
    )
    page.evaluate(
        """() => {
          const player = document.querySelector('#audio-player');
          window.__actionItemSeekTimes = [];
          player.addEventListener('seeked', () => {
            window.__actionItemSeekTimes.push(player.currentTime);
          }, { once: true });
        }"""
    )
    row.locator("[data-action-item-seek]").click()
    source_segment = page.locator(
        f'#segment-list [data-index="{item["segment_index"]}"]'
    )
    source_highlight = source_segment.locator("mark.action-item-source-highlight")
    source_highlight.wait_for(state="visible", timeout=5_000)
    assert source_highlight.inner_text() == item["source_text"], (
        f"行动项未精确定位到关联原文：{source_highlight.inner_text()} != {item['source_text']}"
    )
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return window.__actionItemSeekTimes?.length > 0
            && !player.paused
            && !document.querySelector('#playback-location').hidden;
        }""",
        timeout=15_000,
    )
    seek_times = page.evaluate("() => window.__actionItemSeekTimes")
    assert abs(float(seek_times[0]) - float(item["start"])) < 1, (
        f"行动项未跳转到对应录音位置：{seek_times[0]} != {item['start']}"
    )
    assert page.locator("#playback-location-text").inner_text() == item["source_text"]


def verify_markdown_export(
    page: Page,
    download_dir: Path,
    action_items_path: Path,
    item: dict[str, object],
) -> None:
    persisted = json.loads(action_items_path.read_text(encoding="utf-8"))
    assert persisted == [item], "持久化清单与页面/API 返回的行动项不一致。"
    persisted_item = persisted[0]
    with page.expect_download(timeout=30_000) as event:
        page.locator("#action-items-export-markdown").click()
    markdown_path = download_dir / "meeting-action-items.md"
    event.value.save_as(markdown_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    checked = "x" if persisted_item.get("status") == "done" else " "
    assert f"- [{checked}] {persisted_item['text']}" in markdown
    assert str(persisted_item["text"]) in markdown
    assert f"负责人：{persisted_item['assignee']}" in markdown
    assert f"截止日期：{persisted_item['due_date']}" in markdown
    assert str(persisted_item["source_text"]) in markdown
    total_seconds = round(float(persisted_item["start"]))
    hours, remainder = divmod(total_seconds, 3_600)
    minutes, seconds = divmod(remainder, 60)
    assert f"{hours:02}:{minutes:02}:{seconds:02}" in markdown
    total_seconds = round(float(persisted_item["end"]))
    hours, remainder = divmod(total_seconds, 3_600)
    minutes, seconds = divmod(remainder, 60)
    assert f"{hours:02}:{minutes:02}:{seconds:02}" in markdown


def verify_meeting_markdown_export(
    page: Page, download_dir: Path, item: dict[str, object]
) -> None:
    with page.expect_download(timeout=30_000) as event:
        page.locator("#export-markdown").click()
    markdown_path = download_dir / "meeting-transcript.md"
    event.value.save_as(markdown_path)
    markdown = markdown_path.read_text(encoding="utf-8")
    transcript, heading, action_items_markdown = markdown.partition("\n## 会议行动项\n")
    assert heading, "完整会议 Markdown 没有包含行动项章节。"
    assert str(item["source_text"]) in transcript, "完整会议 Markdown 丢失了转写原文。"
    checked = "x" if item.get("status") == "done" else " "
    assert f"- [{checked}] {item['text']}" in action_items_markdown
    assert f"负责人：{item['assignee']}" in action_items_markdown
    assert f"截止日期：{item['due_date']}" in action_items_markdown
    assert str(item["source_text"]) in action_items_markdown


def assert_restored_item(
    restored: dict[str, object], expected: dict[str, object]
) -> None:
    """确认重启后行动项的内容、状态和原文锚点全部保留。"""
    for field in (
        "id",
        "text",
        "assignee",
        "due_date",
        "status",
        "source_text",
        "segment_index",
        "char_start",
        "char_end",
        "start",
        "end",
    ):
        assert restored[field] == expected[field], f"服务重启后行动项字段未保留：{field}"


def run(offline: bool = True, evidence_dir: Path | None = None) -> None:
    recording = OFFLINE_RECORDING if offline else RECORDING
    if not recording.is_file():
        raise FileNotFoundError(f"找不到冒烟录音：{recording}")
    if evidence_dir is not None:
        evidence_dir.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke`，并将 "
            "PLAYWRIGHT_BROWSERS_PATH 指向已安装的 Chromium 浏览器目录。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-action-items-smoke-") as temporary:
        temp_dir = Path(temporary)
        environment = os.environ.copy()
        environment["TMPDIR"] = str(temp_dir)
        data_dir = temp_dir / "meeting-data"
        environment["MTS_DATA_DIR"] = str(data_dir)
        if offline:
            offline_meeting_id = prepare_offline_meeting(data_dir)
        else:
            offline_meeting_id = None
            environment.setdefault("MTS_MODEL_CACHE", str(temp_dir / "models"))
            environment["MTS_LANGUAGE"] = "en"
            environment["MTS_MODEL"] = environment.get("MTS_MODEL", "tiny.en")
        action_items_path = (
            data_dir / "meetings" / offline_meeting_id / "action_items.json"
            if offline_meeting_id
            else data_dir / "action_items.json"
        )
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
            page.on(
                "console",
                lambda message: browser_errors.append(f"console.error: {message.text}")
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
            app: subprocess.Popen[bytes] | None = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                if offline:
                    assert offline_meeting_id is not None
                    ui_steps = open_saved_meeting_from_search(
                        page, offline_meeting_id, evidence_dir
                    )
                    if evidence_dir is not None:
                        (evidence_dir / "ui-flow.json").write_text(
                            json.dumps(
                                {
                                    "opened_via": "跨会议搜索结果按钮",
                                    "meeting_id": offline_meeting_id,
                                    "meeting_name": "行动项脱敏离线冒烟",
                                    "steps": ui_steps,
                                },
                                ensure_ascii=False,
                                indent=2,
                            )
                            + "\n",
                            encoding="utf-8",
                        )
                else:
                    page.locator("#file-input").set_input_files(recording)
                wait_for_transcription(page)

                record = transcript_record(page)
                segments = record["segments"]
                if offline:
                    assert len(segments) == 1
                    assert segments[0]["text"] == OFFLINE_ACTION_TEXT
                else:
                    recognized = " ".join(str(segment["text"]) for segment in segments)
                    assert "Orion will launch in April".casefold() in recognized.casefold(), (
                        f"真实转写未包含预期原话：{recognized}"
                    )

                item = add_generated_candidate(page)
                assert 0 <= int(item["segment_index"]) < len(segments)
                source_segment = segments[int(item["segment_index"])]
                assert item["source_text"] in source_segment["text"]
                assert item["start"] == source_segment["start"]
                assert item["end"] == source_segment["end"]

                item = edit_saved_assignee(page, item)
                item = mark_item_done(page, item)
                click_source_and_verify_audio(page, item)
                verify_markdown_export(page, downloads, action_items_path, item)
                verify_meeting_markdown_export(page, downloads, item)
                if evidence_dir is not None:
                    page.screenshot(
                        path=evidence_dir / "meeting-before-restart.png", full_page=True
                    )

                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                wait_for_transcription(page)
                page.wait_for_function(
                    "document.querySelectorAll('#action-items-list .action-item').length === 1",
                    timeout=30_000,
                )

                restored_items = action_items(page)
                assert len(restored_items) == 1, (
                    f"服务重启后应恢复 1 条行动项，实际为 {len(restored_items)} 条。"
                )
                restored = restored_items[0]
                assert_restored_item(restored, item)
                click_source_and_verify_audio(page, restored)
                verify_markdown_export(page, downloads, action_items_path, restored)
                verify_meeting_markdown_export(page, downloads, restored)
                if evidence_dir is not None:
                    page.screenshot(
                        path=evidence_dir / "meeting-after-restart.png", full_page=True
                    )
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
                if evidence_dir is not None:
                    (evidence_dir / "browser_errors.json").write_text(
                        json.dumps(browser_errors, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    if log_path.exists():
                        server_log = log_path.read_text(encoding="utf-8", errors="replace")
                        (evidence_dir / "server.log").write_text(
                            server_log.replace("127.0.0.1", "[loopback]"), encoding="utf-8"
                        )
                    if action_items_path.exists():
                        shutil.copy2(action_items_path, evidence_dir / "action_items.json")
                    for download in downloads.iterdir():
                        if download.is_file():
                            shutil.copy2(download, evidence_dir / download.name)
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    if offline:
        print(
            "通过：脱敏离线浏览器冒烟、候选生成、编辑负责人和截止日期、标记完成、"
            "重启保留、来源音频跳转播放、独立行动项及完整会议 Markdown 导出断言。"
        )
    else:
        print(
            "通过：真实录音转写、生成候选、修改负责人和截止日期、标记完成、"
            "重启恢复、回听来源片段、独立行动项及完整会议 Markdown 导出断言。"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--offline",
        dest="offline",
        action="store_true",
        help="使用脱敏预置转写和真实 WAV，通过 Chromium 页面验证而不运行 ASR（默认）。",
    )
    mode.add_argument(
        "--online",
        dest="offline",
        action="store_false",
        help="上传示例录音并运行真实语音识别模型。",
    )
    parser.set_defaults(offline=True)
    run(offline=parser.parse_args().offline)


if __name__ == "__main__":
    main()
