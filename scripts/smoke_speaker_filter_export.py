"""通过真实浏览器验证按发言人筛选并下载带时间戳的 TXT 和 Markdown。

运行前准备 browser-smoke 依赖，并将 PLAYWRIGHT_BROWSERS_PATH 指向已有 Chromium 缓存。

脚本使用脱敏转写夹具，不会上传录音或调用转写模型。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
import wave
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
EXAMPLE_TRANSCRIPT = json.loads(
    (ROOT / "examples" / "speaker_filter" / "transcript.json").read_text(
        encoding="utf-8"
    )
)
TARGET_SPEAKER = EXAMPLE_TRANSCRIPT["filter_speaker"]
MEETING_NAME = EXAMPLE_TRANSCRIPT["meeting_name"]
MEETING_DATE = EXAMPLE_TRANSCRIPT["meeting_date"]
SPEAKERS = EXAMPLE_TRANSCRIPT["speakers"]
NO_MATCH_QUERY = "不存在的会议原话"
NO_MATCH_EXPORT_MESSAGE = "没有找到符合筛选条件的转写片段，请检查关键词和筛选条件后重试"
TARGET_SEGMENTS = EXAMPLE_TRANSCRIPT["segments"]


def seed_meeting(
    data_dir: Path,
    *,
    meeting_name: str,
    segments: list[dict[str, object]],
    speakers: list[str],
    audio_duration: float,
) -> str:
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{meeting_id}.wav"
    shutil.copyfile(RECORDING, meeting_dir / audio_name)
    record = {
        "segments": segments,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": speakers,
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": audio_duration,
        "meeting_name": meeting_name,
        "meeting_date": MEETING_DATE,
        "minutes_summary": "",
    }
    (meeting_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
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
        f"选择会议失败：{result}"
    )
    page.reload(wait_until="networkidle")


def verify_meeting_api(page: Page, meeting_id: str) -> None:
    """核对会议列表和选中会议的 API 响应，再继续检查页面控件。"""
    meetings_response = page.evaluate(
        """async () => {
          const response = await fetch('/api/meetings');
          return { status: response.status, body: await response.json() };
        }"""
    )
    assert meetings_response["status"] == 200, f"会议列表 API 失败：{meetings_response}"
    meetings = meetings_response["body"].get("meetings", [])
    selected = next((item for item in meetings if item.get("id") == meeting_id), None)
    assert selected is not None, f"会议列表 API 未返回样例会议：{meetings}"
    assert selected.get("meeting_name") == MEETING_NAME, (
        f"会议列表 API 返回的会议名称不符：{selected}"
    )

    transcript_response = page.evaluate(
        """async () => {
          const response = await fetch('/api/transcript');
          return { status: response.status, body: await response.json() };
        }"""
    )
    assert transcript_response["status"] == 200, (
        f"选中会议转写 API 失败：{transcript_response}"
    )
    transcript = transcript_response["body"]
    assert transcript.get("meeting_id") == meeting_id, (
        f"选中会议转写 API 返回的会议 ID 不符：{transcript}"
    )
    assert transcript.get("segments") == TARGET_SEGMENTS, (
        f"选中会议转写 API 返回的片段不符：{transcript.get('segments')}"
    )


def verify_speaker_filter_and_export(page: Page, downloads: Path) -> None:
    page.locator("#speaker-filter").select_option(f"speaker:{TARGET_SPEAKER}")
    rows = page.locator("#segment-list .segment")
    page.wait_for_function(
        """() => {
          const rows = [...document.querySelectorAll('#segment-list .segment')];
          return rows.length === 4 && rows.filter(row => !row.hidden).length === 2;
        }""",
        timeout=30_000,
    )
    assert rows.nth(0).is_visible() and rows.nth(3).is_visible(), (
        "筛选后没有保留目标发言人的两个片段。"
    )
    assert rows.nth(1).is_hidden() and rows.nth(2).is_hidden(), (
        "筛选后仍显示其他发言人或未标注的片段。"
    )
    assert page.locator("#segment-count").inner_text().strip() == "2 / 4 段"

    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#speaker-export").click()
    download_path = downloads / "speaker-filter.txt"
    download_event.value.save_as(download_path)
    actual_lines = download_path.read_text(encoding="utf-8").splitlines()
    expected_lines = [
        f"[00:00:01:000–00:00:02:500] {TARGET_SPEAKER}：确认新版本周五发布。",
        f"[00:00:07:000–00:00:08:000] {TARGET_SPEAKER}：我再补充一项。",
    ]
    assert actual_lines == expected_lines, (
        f"按发言人下载的 TXT 内容不符：{actual_lines} != {expected_lines}"
    )

    page.locator("#speaker-export-format").select_option("markdown")
    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#speaker-export").click()
    markdown_path = downloads / "speaker-filter.md"
    download_event.value.save_as(markdown_path)
    actual_markdown = markdown_path.read_text(encoding="utf-8")
    expected_markdown = (
        f"# 发言人摘要：{TARGET_SPEAKER}\n\n"
        f"**00:00:01:000–00:00:02:500** {TARGET_SPEAKER}：确认新版本周五发布。\n\n"
        f"**00:00:07:000–00:00:08:000** {TARGET_SPEAKER}：我再补充一项。\n"
    )
    assert actual_markdown == expected_markdown, (
        f"按发言人下载的 Markdown 内容或时间戳不符：\n{actual_markdown}"
    )

    page.locator("#speaker-export-format").select_option("txt")
    page.locator("#time-range-start").fill("6.5")
    page.locator("#time-range-end").fill("7.5")
    page.wait_for_function(
        """() => {
          const rows = [...document.querySelectorAll('#segment-list .segment')];
          return rows.filter(row => !row.hidden).map(row => row.dataset.index).join(',') === '3';
        }""",
        timeout=30_000,
    )
    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#speaker-export").click()
    range_path = downloads / "speaker-filter-time-range.txt"
    download_event.value.save_as(range_path)
    range_lines = range_path.read_text(encoding="utf-8").splitlines()
    assert range_lines == [
        f"[00:00:07:000–00:00:08:000] {TARGET_SPEAKER}：我再补充一项。"
    ], f"筛选结果导出未遵循当前时间范围：{range_lines}"
    page.locator("#time-range-start").fill("")
    page.locator("#time-range-end").fill("")

def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到脱敏冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先在当前 Python 环境安装 browser-smoke 依赖。"
        ) from error

    with wave.open(str(RECORDING), "rb") as audio:
        audio_duration = audio.getnframes() / audio.getframerate()

    with tempfile.TemporaryDirectory(prefix="speaker-filter-export-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        named_meeting_id = seed_meeting(
            data_dir,
            meeting_name=MEETING_NAME,
            segments=TARGET_SEGMENTS,
            speakers=SPEAKERS,
            audio_duration=audio_duration,
        )

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        app = None

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            browser_errors: list[str] = []
            page.on(
                "console",
                lambda message: browser_errors.append(
                    f"console.error: {message.text} ({message.location})"
                )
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

                # 先经 HTTP/API 入口确认服务载入了预置会议，再从 UI 选择会议。
                meetings_response = page.evaluate(
                    """async () => {
                      const response = await fetch('/api/meetings');
                      return { status: response.status, body: await response.json() };
                    }"""
                )
                assert meetings_response["status"] == 200, (
                    f"会议列表 API 失败：{meetings_response}"
                )
                select_meeting(page, named_meeting_id)
                verify_meeting_api(page, named_meeting_id)
                page.locator('#segment-list .segment[data-index="3"]').wait_for()
                verify_speaker_filter_and_export(page, downloads)

                page.locator("#speaker-filter").select_option(f"speaker:{TARGET_SPEAKER}")
                page.locator("#search-input").fill(NO_MATCH_QUERY)
                page.wait_for_function(
                    """() => {
                      const rows = [...document.querySelectorAll('#segment-list .segment')];
                      return rows.length === 4 && rows.every(row => row.hidden)
                        && document.querySelector('#search-input').value === '不存在的会议原话'
                        && !document.querySelector('#empty-search').hidden;
                    }""",
                    timeout=30_000,
                )
                assert page.locator("#empty-search").inner_text().strip() == (
                    "没有找到符合条件的片段"
                ), "无匹配筛选结果时没有显示清晰提示。"
                assert page.locator("#segment-count").inner_text().strip() == "0 / 4 段"
                page.locator("#speaker-export").click()
                page.wait_for_function(
                    "expected => document.querySelector('#speaker-export-status-message')"
                    ".textContent.trim() === expected",
                    arg=NO_MATCH_EXPORT_MESSAGE,
                    timeout=30_000,
                )
                assert page.locator("#speaker-export-status").evaluate(
                    "element => element.classList.contains('error')"
                ), "无匹配筛选导出提示未标记为错误。"
                if browser_errors:
                    raise AssertionError(
                        "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                        + "\n".join(browser_errors)
                    )
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print("通过：发言人和时间范围筛选、TXT 与 Markdown 下载内容及无匹配提示均符合预期。")


if __name__ == "__main__":
    run()
