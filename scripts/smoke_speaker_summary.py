"""通过真实浏览器验证发言统计查看、定位回听和 TXT 导出。

脚本使用脱敏的预置转写片段和静音 WAV，不会上传录音或调用 ASR 模型。
运行前准备 browser-smoke 依赖，并将 PLAYWRIGHT_BROWSERS_PATH 指向已有 Chromium 缓存。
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
TARGET_SPEAKER = "林然（产品）"
OTHER_SPEAKER = "周宁"
SEGMENTS = [
    {
        "start": 1.0,
        "end": 2.5,
        "text": "确认新版本周五发布。",
        "speaker": TARGET_SPEAKER,
    },
    {
        "start": 3.0,
        "end": 4.5,
        "text": "研发团队提交测试结果。",
        "speaker": OTHER_SPEAKER,
    },
    {"start": 5.0, "end": 6.0, "text": "开场补充。", "speaker": None},
    {
        "start": 7.0,
        "end": 8.0,
        "text": "我再补充一项。",
        "speaker": TARGET_SPEAKER,
    },
]


def seed_meeting(data_dir: Path, audio_duration: float) -> str:
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{meeting_id}.wav"
    shutil.copyfile(RECORDING, meeting_dir / audio_name)
    record = {
        "segments": SEGMENTS,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": [TARGET_SPEAKER, OTHER_SPEAKER],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": audio_duration,
        "meeting_name": "发言统计冒烟示例",
        "meeting_date": "2026-12-14",
        "minutes_summary": "确认新版本周五发布，研发团队提交测试结果。",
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


def verify_summary_and_seek(page: Page) -> None:
    page.locator('#segment-list .segment[data-index="3"]').wait_for()
    page.locator("#speaker-summary .speaker-stat-item").nth(0).wait_for()
    assert page.locator("#minutes-summary").input_value() == (
        "确认新版本周五发布，研发团队提交测试结果。"
    )

    target_stat = page.locator(
        f'.speaker-stat-item[data-speaker-stat="{TARGET_SPEAKER}"]'
    )
    target_stat.wait_for()
    stat_text = target_stat.inner_text()
    assert "时长 2.50秒" in stat_text
    assert "轮次 2" in stat_text
    assert "时长占比 50.0%" in stat_text
    assert "轮次占比 50.0%" in stat_text

    rows = page.locator("#segment-list .segment")
    page.locator("#speaker-filter").select_option(f"speaker:{TARGET_SPEAKER}")
    page.wait_for_function(
        """() => {
          const rows = [...document.querySelectorAll('#segment-list .segment')];
          return rows.length === 4 && rows.filter(row => !row.hidden).length === 2;
        }""",
        timeout=30_000,
    )
    assert rows.nth(1).is_hidden() and rows.nth(2).is_hidden(), (
        "筛选发言人后仍显示了非目标片段。"
    )

    page.evaluate(
        """() => {
          const player = document.querySelector('#audio-player');
          player.addEventListener('seeked', () => {
            window.speakerSummarySeekTime = player.currentTime;
          }, { once: true });
        }"""
    )
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=30_000,
    )
    target_stat.click()
    assert page.locator("#speaker-filter").input_value() == "all"
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return Math.abs(player.currentTime - 1) < 0.25;
        }""",
        timeout=15_000,
    )
    assert page.locator('#segment-list .segment[data-index="1"]').is_visible(), (
        "查看发言统计后没有恢复并显示目标片段附近的转写。"
    )


def verify_transcript_api(page: Page) -> None:
    record = page.evaluate(
        """async () => await (await fetch('/api/transcript')).json()"""
    )
    stats = {row["speaker"]: row for row in record["speaker_stats"]}
    assert stats[TARGET_SPEAKER] == {
        "speaker": TARGET_SPEAKER,
        "count": 2,
        "duration_seconds": 2.5,
        "duration_share": 0.5,
        "count_share": 0.5,
    }
    assert stats[OTHER_SPEAKER]["count"] == 1
    assert stats[OTHER_SPEAKER]["duration_seconds"] == 1.5
    assert stats[None]["count"] == 1
    assert stats[None]["duration_seconds"] == 1.0
    assert record["speaker_summary"]


def verify_speaker_export(page: Page, downloads: Path) -> None:
    page.locator("#speaker-filter").select_option(f"speaker:{TARGET_SPEAKER}")
    page.wait_for_function(
        """() => [...document.querySelectorAll('#segment-list .segment')]
          .filter(row => !row.hidden).length === 2""",
        timeout=30_000,
    )
    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#speaker-export").click()
    download = download_event.value
    assert download.suggested_filename == f"{TARGET_SPEAKER}-transcript.txt"
    download_path = downloads / download.suggested_filename
    download.save_as(download_path)
    assert download_path.read_text(encoding="utf-8").splitlines() == [
        f"[00:00:01:000–00:00:02:500] {TARGET_SPEAKER}：确认新版本周五发布。",
        f"[00:00:07:000–00:00:08:000] {TARGET_SPEAKER}：我再补充一项。",
    ]


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到脱敏冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke` 并执行 `uv run playwright install chromium`。"
        ) from error

    with wave.open(str(RECORDING), "rb") as audio:
        audio_duration = audio.getnframes() / audio.getframerate()

    with tempfile.TemporaryDirectory(prefix="speaker-summary-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        meeting_id = seed_meeting(data_dir, audio_duration)
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        app = None

        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except Exception as error:
                raise RuntimeError(
                    "未找到可用的 Playwright Chromium，请先执行 `uv run playwright install chromium`。"
                ) from error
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
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                select_meeting(page, meeting_id)
                verify_transcript_api(page)
                verify_summary_and_seek(page)
                verify_speaker_export(page, downloads)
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

    print("通过：发言统计、摘要定位和发言人 TXT 导出均符合预期。")


if __name__ == "__main__":
    run()
