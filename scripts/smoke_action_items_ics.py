"""通过真实 Chromium UI 验证行动项 iCalendar 导出和无截止日期跳过行为。

该离线流程仅准备临时会议转写，不运行 ASR。需要已安装的浏览器冒烟依赖和
Chromium，并将 Playwright 指向缓存目录，例如：
    PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright uv run python scripts/smoke_action_items_ics.py
"""

from __future__ import annotations

import json
import os
import re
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
OFFLINE_RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
MEETING_NAME = "行动项日历导出冒烟会议"
MEETING_DATE = "2026-12-14"
TASK_WITH_DEADLINE = "提交预算方案"
ASSIGNEE_WITH_DEADLINE = "林青"
DEADLINE = "2026-12-20"
TASK_WITHOUT_DEADLINE = "整理会议纪要"
ASSIGNEE_WITHOUT_DEADLINE = "周敏"
TRANSCRIPT_SEGMENTS = [
    {
        "start": 1.0,
        "end": 4.0,
        "text": "讨论预算安排，并记录相关原始发言。",
        "speaker": "发言人甲",
    },
    {
        "start": 5.0,
        "end": 8.0,
        "text": "讨论会议纪要安排，并记录后续原始发言。",
        "speaker": "发言人乙",
    },
]


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(port: int, environment: dict[str, str], log_path: Path) -> subprocess.Popen[bytes]:
    command = [
        sys.executable,
        "-B",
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
    shutil.copyfile(OFFLINE_RECORDING, meeting_dir / audio_name)
    transcript = {
        "segments": TRANSCRIPT_SEGMENTS,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": ["发言人甲", "发言人乙"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": 11.0,
        "meeting_name": MEETING_NAME,
        "meeting_date": MEETING_DATE,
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
    page.locator("#meeting-search-query").fill(TRANSCRIPT_SEGMENTS[0]["text"])
    page.wait_for_function(
        "document.querySelectorAll('#meeting-search-results .meeting-search-result').length === 1",
        timeout=30_000,
    )
    page.locator("#meeting-search-results .meeting-search-result").click()
    page.wait_for_function(
        """async expected => {
          if (document.querySelector('#meeting-search-meeting').value !== expected.meeting_id) return false;
          const response = await fetch('/api/transcript');
          const transcript = await response.json();
          return transcript.meeting_id === expected.meeting_id
            && transcript.segments.length === 2
            && transcript.segments[0].text === expected.first_segment;
        }""",
        arg={"meeting_id": meeting_id, "first_segment": TRANSCRIPT_SEGMENTS[0]["text"]},
        timeout=30_000,
    )
    page.wait_for_function(
        """() => document.querySelectorAll('#segment-list .segment').length === 2
          && document.querySelector('#audio-player').readyState >= 1""",
        timeout=30_000,
    )


def create_action_item_from_segment(
    page: Page,
    segment_index: int,
    *,
    task: str,
    assignee: str,
    due_date: str,
) -> dict[str, object]:
    row = page.locator("#segment-list .segment").nth(segment_index)
    row.locator('[data-action="add-action-item"]').click()
    form = row.locator(".action-item-form")
    form.locator('[name="text"]').fill(task)
    form.locator('[name="assignee"]').fill(assignee)
    form.locator('[name="due_date"]').fill(due_date)
    form.locator('[data-action="save-action-item"]').click()

    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/action-items?status=all');
          const data = await response.json();
          return data.items.some(item => item.text === expected.text
            && item.assignee === expected.assignee
            && item.due_date === expected.due_date);
        }""",
        arg={"text": task, "assignee": assignee, "due_date": due_date},
        timeout=30_000,
    )
    items = page.evaluate(
        """async () => {
          const response = await fetch('/api/action-items?status=all');
          if (!response.ok) throw new Error(`读取行动项失败：HTTP ${response.status}`);
          return (await response.json()).items;
        }"""
    )
    matches = [item for item in items if item["text"] == task]
    assert len(matches) == 1, f"UI 创建后应恰有一条“{task}”，实际为 {len(matches)} 条。"
    item = matches[0]
    assert item["assignee"] == assignee
    assert item["due_date"] == due_date
    assert item["source_text"] == TRANSCRIPT_SEGMENTS[segment_index]["text"]
    return item


def unfold_icalendar(content: str) -> list[str]:
    physical_lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    logical_lines: list[str] = []
    for line in physical_lines:
        if line.startswith((" ", "\t")) and logical_lines:
            logical_lines[-1] += line[1:]
        elif line:
            logical_lines.append(line)
    return logical_lines


def unescape_icalendar_text(value: str) -> str:
    return re.sub(r"\\([\\,;Nn])", lambda match: "\n" if match[1] in "Nn" else match[1], value)


def parse_icalendar_events(content: str) -> list[dict[str, list[str]]]:
    events: list[dict[str, list[str]]] = []
    current: dict[str, list[str]] | None = None
    for line in unfold_icalendar(content):
        if line == "BEGIN:VEVENT":
            assert current is None, "日历事件意外嵌套。"
            current = {}
        elif line == "END:VEVENT":
            assert current is not None, "日历事件缺少 BEGIN:VEVENT。"
            events.append(current)
            current = None
        elif current is not None and ":" in line:
            property_name, value = line.split(":", 1)
            name = property_name.split(";", 1)[0].upper()
            current.setdefault(name, []).append(unescape_icalendar_text(value))
    assert current is None, "日历事件缺少 END:VEVENT。"
    return events


def verify_icalendar(path: Path) -> None:
    content = path.read_text(encoding="utf-8")
    assert content.startswith("BEGIN:VCALENDAR"), "下载内容不是 iCalendar 文件。"
    assert content.rstrip().endswith("END:VCALENDAR"), "iCalendar 日历没有闭合。"
    events = parse_icalendar_events(content)
    assert len(events) == 1, f"应导出 1 个有截止日期的事件，实际为 {len(events)} 个。"

    event = events[0]
    assert event.get("SUMMARY") == [TASK_WITH_DEADLINE], (
        f"日历事件标题不符：{event.get('SUMMARY')}"
    )
    date_values = event.get("DTSTART", []) + event.get("DUE", [])
    assert DEADLINE.replace("-", "") in date_values, (
        f"日历事件没有截止日 {DEADLINE}：{date_values}"
    )
    property_text = "\n".join(
        value for values in event.values() for value in values
    )
    assert ASSIGNEE_WITH_DEADLINE in property_text, "日历事件没有负责人。"
    assert MEETING_NAME in property_text, "日历事件没有来源会议。"
    assert TASK_WITHOUT_DEADLINE not in content, "无截止日期的行动项不应进入日历。"


def verify_skip_feedback(response_headers: dict[str, str], page: Page) -> None:
    headers = {name.lower(): value for name, value in response_headers.items()}
    assert headers.get("x-mts-ics-exported-count") == "1", (
        f"ICS 响应导出数量不符：{headers.get('x-mts-ics-exported-count')}"
    )
    assert headers.get("x-mts-ics-skipped-count") == "1", (
        f"ICS 响应跳过数量不符：{headers.get('x-mts-ics-skipped-count')}"
    )
    status = page.locator("#action-items-export-status")
    status.wait_for(state="visible", timeout=10_000)
    assert "已导出 1 项日历行动项" in status.inner_text(), status.inner_text()
    assert "1 项因缺少有效截止日期而跳过" in status.inner_text(), status.inner_text()


def run() -> None:
    if not OFFLINE_RECORDING.is_file():
        raise FileNotFoundError(f"找不到离线音频 fixture：{OFFLINE_RECORDING}")
    browsers_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if not browsers_path:
        raise RuntimeError(
            "请将 PLAYWRIGHT_BROWSERS_PATH 指向已安装的 Chromium 缓存目录，"
            "例如 /root/.cache/ms-playwright。脚本不会安装浏览器。"
        )
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke`。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-action-items-ics-smoke-") as temporary:
        temp_dir = Path(temporary)
        process_tmp = temp_dir / "tmp"
        process_tmp.mkdir()
        environment = os.environ.copy()
        environment["TMPDIR"] = str(process_tmp)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        data_dir = temp_dir / "meeting-data"
        environment["MTS_DATA_DIR"] = str(data_dir)
        meeting_id = prepare_offline_meeting(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        app: subprocess.Popen[bytes] | None = None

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
            try:
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                open_saved_meeting(page, meeting_id)

                dated_item = create_action_item_from_segment(
                    page,
                    0,
                    task=TASK_WITH_DEADLINE,
                    assignee=ASSIGNEE_WITH_DEADLINE,
                    due_date=DEADLINE,
                )
                undated_item = create_action_item_from_segment(
                    page,
                    1,
                    task=TASK_WITHOUT_DEADLINE,
                    assignee=ASSIGNEE_WITHOUT_DEADLINE,
                    due_date="",
                )
                assert dated_item["id"] != undated_item["id"]
                assert dated_item["source_text"] != undated_item["source_text"]

                export_link = page.locator("#action-items-export-ics")
                assert export_link.get_attribute("download") is not None
                href = export_link.get_attribute("href") or ""
                assert "ics" in href.lower(), f"日历导出链接缺少 ICS 格式：{href}"
                with (
                    page.expect_download(timeout=30_000) as download_event,
                    page.expect_response(
                        lambda response: "/api/action-items/export" in response.url
                        and "ics" in response.url.lower(),
                        timeout=30_000,
                    ) as response_event,
                ):
                    export_link.click()
                download = download_event.value
                response = response_event.value
                assert response.status == 200, f"ICS 导出失败：HTTP {response.status}"
                filename = download.suggested_filename
                assert filename.lower().endswith(".ics"), f"下载文件名不是 .ics：{filename}"
                download_path = downloads / filename
                download.save_as(download_path)
                verify_icalendar(download_path)
                verify_skip_feedback(response.headers, page)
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
        "通过：真实本地应用与 Chromium UI 创建 2 条行动项，"
        "下载并解析 ICS，验证标题、负责人、截止日、来源会议和 1 条无截止日期跳过结果。"
    )


if __name__ == "__main__":
    run()
