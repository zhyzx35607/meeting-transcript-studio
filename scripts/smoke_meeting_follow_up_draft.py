"""在真实 Chromium 中验证会议跟进草稿的生成、编辑、复制和下载。

脚本使用临时脱敏会议数据和静音 WAV，不会上传录音或调用 ASR 模型。
运行前准备 browser-smoke 依赖，并将 PLAYWRIGHT_BROWSERS_PATH 指向已有 Chromium 缓存。
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
import wave
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

from meeting_transcript_studio.action_items.items import create_item

if TYPE_CHECKING:
    from playwright.sync_api import Page


MEETING_NAME = "跟进草稿脱敏冒烟会议"
MEETING_DATE = "2026-12-15"
SUMMARY = "确认先完成数据校验，再安排灰度发布。"
ACTION_TEXT = "周宁负责在2026年12月20日前提交数据校验报告。"
ASSIGNEE = "周宁"
SPEAKER = "林然"
START_SECONDS = 37.5
EDITED_SUMMARY = "浏览器冒烟脚本已编辑会议结论。"
EDITED_ASSIGNEE = "冒烟编辑负责人"
EDIT_MARKER = "FOLLOW_UP_DRAFT_EDIT_SMOKE_MARKER"

DRAFT_GENERATE = "#follow-up-generate"
DRAFT_EDITOR = "#follow-up-draft"
DRAFT_COPY = "#follow-up-copy"
DRAFT_DOWNLOAD = "#follow-up-download"


def report(message: str) -> None:
    print(f"[会议跟进草稿冒烟] {message}", flush=True)


def write_silent_audio(path: Path, duration: float) -> None:
    sample_rate = 8_000
    frame_count = int(sample_rate * duration)
    silence = b"\0\0" * sample_rate
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        for _ in range(int(duration)):
            audio.writeframesraw(silence)
        remainder = frame_count % sample_rate
        if remainder:
            audio.writeframesraw(b"\0\0" * remainder)
        audio.writeframes(b"")


def prepare_meeting(data_dir: Path) -> str:
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{meeting_id}.wav"
    write_silent_audio(meeting_dir / audio_name, duration=45)
    segments = [
        {
            "start": START_SECONDS,
            "end": 41.0,
            "text": ACTION_TEXT,
            "speaker": SPEAKER,
        }
    ]
    record = {
        "segments": segments,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": [SPEAKER],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": 45.0,
        "meeting_name": MEETING_NAME,
        "meeting_date": MEETING_DATE,
        "minutes_summary": SUMMARY,
    }
    (meeting_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    create_item(
        meeting_dir / "action_items.json",
        segments,
        0,
        assignee=ASSIGNEE,
        due_date="2026-12-20",
        selected_text=ACTION_TEXT,
        source_text=ACTION_TEXT,
    )
    return meeting_id


def select_meeting(page: Page, meeting_id: str) -> None:
    result = page.evaluate(
        """async meetingId => {
          const response = await fetch('/api/meetings/select', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ meeting_id: meetingId }),
          });
          return { ok: response.ok, body: await response.json() };
        }""",
        meeting_id,
    )
    assert result["ok"] and result["body"].get("meeting_id") == meeting_id, (
        f"选择测试会议失败：{result}"
    )
    page.reload(wait_until="networkidle")


def get_generated_draft(page: Page) -> str:
    return str(
        page.evaluate(
            """async () => {
              const response = await fetch('/api/follow-up-draft');
              if (!response.ok) throw new Error(`读取草稿失败：HTTP ${response.status}`);
              return (await response.json()).draft;
            }"""
        )
    )


def verify_initial_draft(page: Page) -> str:
    page.locator(DRAFT_GENERATE).click()
    draft = get_generated_draft(page)
    editor = page.locator(DRAFT_EDITOR)
    editor.wait_for(state="visible")
    page.wait_for_function(
        "expected => document.querySelector('#follow-up-draft').value === expected",
        arg=draft,
    )
    expected_fragments = (
        MEETING_NAME,
        MEETING_DATE,
        SUMMARY,
        ACTION_TEXT,
        f"负责人：{ASSIGNEE}",
        "截止日期：2026-12-20",
        "转录来源：时间戳：00:37.5",
        f"发言人：{SPEAKER}",
    )
    missing = [fragment for fragment in expected_fragments if fragment not in draft]
    assert not missing, f"生成的会议草稿缺少预期内容：{missing}\n{draft}"
    assert editor.is_editable(), "草稿编辑框不可编辑。"
    report("初始草稿包含中文会议结论、行动项负责人和原文时间戳")
    return draft


def verify_copy(page: Page, expected: str) -> None:
    page.locator(DRAFT_COPY).click()
    actual = page.evaluate("() => navigator.clipboard.readText()")
    assert actual == expected, f"剪贴板内容与编辑后的草稿不一致：{actual!r}"
    assert page.locator(DRAFT_EDITOR).input_value() == expected, "复制后编辑内容发生变化。"


def verify_download(page: Page, expected: str, download_dir: Path) -> None:
    with page.expect_download(timeout=30_000) as download_event:
        page.locator(DRAFT_DOWNLOAD).click()
    download = download_event.value
    download_path = download_dir / download.suggested_filename
    download.save_as(download_path)
    actual = download_path.read_text(encoding="utf-8")
    assert actual == expected, f"下载文件内容与编辑后的草稿不一致：{actual!r}"
    assert page.locator(DRAFT_EDITOR).input_value() == expected, "下载后编辑内容发生变化。"


def run() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先在当前 Python 环境安装 browser-smoke 依赖。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-follow-up-draft-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        meeting_id = prepare_meeting(data_dir)
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        download_dir = temp_dir / "downloads"
        download_dir.mkdir()
        app = None

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                accept_downloads=True,
                permissions=["clipboard-read", "clipboard-write"],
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
                lambda response: browser_errors.append(
                    f"HTTP {response.status}: {response.url}"
                )
                if response.status >= 500
                else None,
            )
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                select_meeting(page, meeting_id)
                page.locator('#segment-list .segment[data-index="0"]').wait_for()
                initial_draft = verify_initial_draft(page)
                edited_draft = (
                    initial_draft.replace(SUMMARY, EDITED_SUMMARY)
                    .replace(f"负责人：{ASSIGNEE}", f"负责人：{EDITED_ASSIGNEE}")
                    + f"\n{EDIT_MARKER}"
                )
                editor = page.locator(DRAFT_EDITOR)
                editor.fill(edited_draft)
                assert editor.input_value() == edited_draft, "编辑后的草稿没有保留在编辑框。"
                verify_copy(page, edited_draft)
                report("复制结果保留编辑后的结论、负责人及标记")
                verify_download(page, edited_draft, download_dir)
                report("下载文件完整保留编辑后的草稿")
                assert not browser_errors, (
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

    print("通过：会议跟进草稿生成、编辑、复制和下载内容均符合预期。")


if __name__ == "__main__":
    run()
