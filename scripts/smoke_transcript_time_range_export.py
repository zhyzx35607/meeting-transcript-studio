"""通过真实浏览器验证按时间范围导出转写及无匹配提示。

脚本使用脱敏预置转写片段和静音 WAV，不会上传录音或调用转写模型。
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
        "end": 4.0,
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
        "meeting_name": "转写时间范围导出冒烟",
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


def visible_segment_indexes(page: Page) -> list[int]:
    return [
        int(segment.get_attribute("data-index"))
        for segment in page.locator("#segment-list .segment[data-index]").all()
        if segment.is_visible()
    ]


def wait_for_visible_segments(page: Page, expected: list[int]) -> None:
    page.wait_for_function(
        """expected => Array.from(
          document.querySelectorAll('#segment-list .segment[data-index]')
        ).filter(segment => {
          const style = window.getComputedStyle(segment);
          return style.display !== 'none' && style.visibility !== 'hidden'
            && segment.getClientRects().length > 0;
        }).map(segment => Number(segment.dataset.index)).join(',') === expected.join(',')""",
        arg=expected,
        timeout=30_000,
    )


def verify_time_range_export(page: Page, downloads: Path) -> None:
    page.locator('#segment-list .segment[data-index="3"]').wait_for()
    page.locator("#time-range-start").fill("3.5")
    page.locator("#time-range-end").fill("5.5")
    wait_for_visible_segments(page, [1, 2])
    assert visible_segment_indexes(page) == [1, 2], "时间范围筛选未仅显示相交片段"
    for index in (0, 3):
        assert not page.locator(
            f'#segment-list .segment[data-index="{index}"]'
        ).is_visible(), f"时间范围筛选后索引 {index} 的片段仍可见"

    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#time-range-export").click()
    download_path = downloads / "time-range.txt"
    download_event.value.save_as(download_path)
    actual_lines = download_path.read_text(encoding="utf-8").splitlines()
    expected_lines = [
        f"[00:00:03:000–00:00:04:000] {OTHER_SPEAKER}：研发团队提交测试结果。",
        "[00:00:05:000–00:00:06:000] 未标注：开场补充。",
    ]
    assert actual_lines == expected_lines, (
        f"时间范围下载的 TXT 内容不符：{actual_lines} != {expected_lines}"
    )

    page.locator("#time-range-start").fill("")
    page.locator("#time-range-end").fill("")
    wait_for_visible_segments(page, [0, 1, 2, 3])
    assert visible_segment_indexes(page) == [0, 1, 2, 3], "清空时间范围后未恢复全部片段"

    page.locator("#time-range-start").fill("8.1")
    page.locator("#time-range-end").fill("8.9")
    wait_for_visible_segments(page, [])
    assert visible_segment_indexes(page) == [], "无匹配时间范围后仍显示转写片段"
    page.locator("#time-range-export").click()
    page.wait_for_function(
        """() => {
          const status = document.querySelector('#time-range-export-status');
          return status && status.textContent.trim().length > 0
            && status.classList.contains('error');
        }""",
        timeout=30_000,
    )
    status = page.locator("#time-range-export-status").inner_text().strip()
    assert "时间范围" in status and ("没有" in status or "暂无" in status), (
        f"无匹配时间范围的导出提示不明确：{status}"
    )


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

    with tempfile.TemporaryDirectory(prefix="transcript-time-range-export-smoke-") as temporary:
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
                select_meeting(page, meeting_id)
                verify_time_range_export(page, downloads)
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

    print("通过：时间范围 TXT 下载内容及无匹配导出提示均符合预期。")


if __name__ == "__main__":
    run()
