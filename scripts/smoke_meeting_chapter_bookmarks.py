"""通过真实 Chromium 验证会议章节书签、持久化和无录音定位。

运行前安装 browser-smoke 依赖并准备 Chromium：
    export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
    export UV_PROJECT_ENVIRONMENT="${TMPDIR:-/tmp}/meeting-chapter-bookmarks-venv"
    uv sync --locked --extra browser-smoke
    uv run python scripts/smoke_meeting_chapter_bookmarks.py

测试使用合成静音 WAV 和预置转写，不调用 ASR。截图保存在临时目录下的
meeting-chapter-bookmarks-evidence 文件夹中，不会写入仓库。
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
import wave
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import (
    chapter_markers,
    start_app,
    stop_app,
    transcript_record,
    unused_port,
    wait_for_server,
)

if TYPE_CHECKING:
    from playwright.sync_api import Page


SEGMENTS: list[dict[str, object]] = [
    {"start": 0.0, "end": 3.8, "text": "会议开场，确认本周讨论目标。", "speaker": "发言人 1"},
    {"start": 4.0, "end": 7.0, "text": "接下来讨论预算与阶段目标。", "speaker": "发言人 1"},
    {"start": 7.2, "end": 10.8, "text": "最后介绍发布计划和交付安排。", "speaker": "发言人 1"},
]
PARAGRAPH_TITLE = "预算讨论"
PLAYBACK_TITLE = "发布计划"
RENAMED_TITLE = "预算与阶段目标"
PARAGRAPH_TIME = 4.0
PLAYBACK_TIME = 8.5
OFFLINE_MARKER_ID = "offline-chapter-marker"
OFFLINE_MARKER_TIME = 4.0


def write_synthetic_wav(path: Path, duration: float = 11.0) -> None:
    sample_rate = 16_000
    frame_count = round(sample_rate * duration)
    with wave.open(str(path), "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(sample_rate)
        recording.writeframes(b"\0\0" * frame_count)


def seed_meeting(data_dir: Path, *, with_audio: bool) -> Path | None:
    data_dir.mkdir(parents=True)
    audio_path: Path | None = None
    audio_name: str | None = None
    duration: float | None = None
    markers: list[dict[str, object]] = []

    if with_audio:
        audio_name = f"audio-{uuid.uuid4().hex}.wav"
        audio_path = data_dir / audio_name
        write_synthetic_wav(audio_path)
        duration = 11.0
    else:
        markers = [
            {"id": OFFLINE_MARKER_ID, "title": "无录音章节", "time": OFFLINE_MARKER_TIME}
        ]

    transcript = {
        "segments": SEGMENTS,
        "chapter_markers": markers,
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": ["发言人 1"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": duration,
        "meeting_name": "会议章节书签冒烟",
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return audio_path


def segment_content_hash(record: dict[str, object]) -> str:
    serialized = json.dumps(
        record["segments"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def assert_source_unchanged(
    base_url: str, expected_segments_hash: str, audio_path: Path, expected_audio_hash: str
) -> None:
    record = transcript_record(base_url)
    assert segment_content_hash(record) == expected_segments_hash, "章节操作改动了转写片段内容"
    actual_audio_hash = hashlib.sha256(audio_path.read_bytes()).hexdigest()
    assert actual_audio_hash == expected_audio_hash, "章节操作改动了源音频内容"


def wait_for_segments(page: Page) -> None:
    page.wait_for_function(
        "document.querySelectorAll('#segment-list .segment').length === 3",
        timeout=30_000,
    )


def wait_for_markers(page: Page, expected_count: int) -> None:
    page.wait_for_function(
        "count => document.querySelectorAll('#chapter-list .chapter-item[data-marker-id]').length === count",
        arg=expected_count,
        timeout=15_000,
    )


def wait_for_chapter_markers(
    base_url: str, expected: list[dict[str, object]], timeout: float = 10
) -> list[dict[str, object]]:
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        actual = chapter_markers(base_url)
        if actual == expected:
            return actual
        time.sleep(0.1)
    raise AssertionError(f"会议章节状态不符：{chapter_markers(base_url)!r} != {expected!r}")


def wait_for_player(page: Page) -> None:
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=15_000,
    )


def wait_for_audio_meeting(page: Page, expected_marker_count: int) -> None:
    wait_for_segments(page)
    wait_for_player(page)
    wait_for_markers(page, expected_marker_count)


def verify_audio_bookmarks(
    page: Page,
    base_url: str,
    audio_path: Path,
    expected_segments_hash: str,
    expected_audio_hash: str,
    evidence_dir: Path,
) -> None:
    player = page.locator("#audio-player")
    first_add_button = page.locator(
        '.segment[data-index="1"] button[data-action="add-chapter-marker"]'
    )
    first_add_button.click()
    page.locator("#new-chapter-title").fill(PARAGRAPH_TITLE)
    page.locator("#add-chapter-marker").click()
    page.wait_for_function(
        "document.querySelector('#chapter-status').textContent.includes('已在 00:00:04 添加')",
        timeout=15_000,
    )
    wait_for_markers(page, 1)
    first = chapter_markers(base_url)[0]
    assert first["title"] == PARAGRAPH_TITLE
    assert float(first["time"]) == PARAGRAPH_TIME

    player.evaluate(
        "(audio, time) => { audio.pause(); audio.currentTime = time; }", PLAYBACK_TIME
    )
    page.wait_for_function(
        "time => Math.abs(document.querySelector('#audio-player').currentTime - time) < 0.1",
        arg=PLAYBACK_TIME,
        timeout=10_000,
    )
    page.locator("#new-chapter-title").fill(PLAYBACK_TITLE)
    page.locator("#add-chapter-marker").click()
    page.wait_for_function(
        "document.querySelector('#chapter-status').textContent.includes('已在 00:00:08 添加')",
        timeout=15_000,
    )
    wait_for_markers(page, 2)
    created = chapter_markers(base_url)
    assert [marker["title"] for marker in created] == [PARAGRAPH_TITLE, PLAYBACK_TITLE]
    assert [float(marker["time"]) for marker in created] == [PARAGRAPH_TIME, PLAYBACK_TIME]
    first_id = str(created[0]["id"])
    second_id = str(created[1]["id"])

    first_row = page.locator(f'#chapter-list .chapter-item[data-marker-id="{first_id}"]')
    title_input = first_row.locator('[data-chapter-field="title"]')
    title_input.fill(RENAMED_TITLE)
    title_input.press("Tab")
    page.wait_for_function(
        "({ id, title }) => document.querySelector(`#chapter-list [data-marker-id=\"${id}\"] [data-chapter-field=\"title\"]`)?.value === title",
        arg={"id": first_id, "title": RENAMED_TITLE},
        timeout=15_000,
    )
    expected_markers = [
        {"id": first_id, "title": RENAMED_TITLE, "time": PARAGRAPH_TIME},
        {"id": second_id, "title": PLAYBACK_TITLE, "time": PLAYBACK_TIME},
    ]
    wait_for_chapter_markers(base_url, expected_markers)
    assert_source_unchanged(base_url, expected_segments_hash, audio_path, expected_audio_hash)
    page.screenshot(path=str(evidence_dir / "audio-bookmarks.png"), full_page=True)

    page.locator(
        f'#chapter-list .chapter-item[data-marker-id="{first_id}"] '
        '[data-chapter-action="seek"]'
    ).click()
    playback_state = page.wait_for_function(
        "time => { const audio = document.querySelector('#audio-player'); return !audio.paused && Math.abs(audio.currentTime - time) < 0.4 ? { currentTime: audio.currentTime, paused: audio.paused } : false; }",
        arg=PARAGRAPH_TIME,
        timeout=15_000,
    ).json_value()
    page.wait_for_function(
        "document.querySelector('#segment-list .segment[data-index=\"1\"]')?.classList.contains('is-targeted')",
        timeout=10_000,
    )
    assert playback_state["paused"] is False
    assert abs(float(playback_state["currentTime"]) - float(first["time"])) < 0.4
    page.screenshot(path=str(evidence_dir / "chapter-playback.png"), full_page=True)
    assert_source_unchanged(base_url, expected_segments_hash, audio_path, expected_audio_hash)

    page.reload(wait_until="networkidle")
    wait_for_audio_meeting(page, 2)
    wait_for_chapter_markers(base_url, expected_markers)
    assert_source_unchanged(base_url, expected_segments_hash, audio_path, expected_audio_hash)

    return expected_markers


def verify_offline_chapter(page: Page, base_url: str, expected_segments_hash: str, evidence_dir: Path) -> None:
    wait_for_segments(page)
    wait_for_markers(page, 1)
    offline_record = transcript_record(base_url)
    assert offline_record["audio_available"] is False
    marker_button = page.locator(
        f'#chapter-list .chapter-item[data-marker-id="{OFFLINE_MARKER_ID}"] '
        '[data-chapter-action="seek"]'
    )
    marker_title = marker_button.get_attribute("title") or ""
    assert "跳转到章节起点并播放" not in marker_title, (
        f"无录音章节按钮错误地承诺了播放：{marker_title}"
    )
    assert "没有可播放录音" in marker_title
    assert "当前没有可播放录音" in (marker_button.get_attribute("aria-label") or "")

    marker_button.click()
    page.wait_for_function(
        "document.querySelector('#chapter-status').textContent === '已定位到对应转写文本；当前会议没有可播放录音。'",
        timeout=10_000,
    )
    page.wait_for_function(
        "document.querySelector('#segment-list .segment[data-index=\"1\"]')?.classList.contains('is-targeted')",
        timeout=10_000,
    )
    player_state = page.locator("#audio-player").evaluate(
        "audio => ({ paused: audio.paused, currentSrc: audio.currentSrc })"
    )
    assert player_state["paused"] is True, "无录音章节定位意外开始了播放"
    assert player_state["currentSrc"] == "", "无录音会议播放器仍存在媒体来源"
    assert segment_content_hash(offline_record) == expected_segments_hash
    page.screenshot(path=str(evidence_dir / "offline-chapter-focus.png"), full_page=True)


def run() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 并准备 Chromium。"
        ) from error

    evidence_dir = Path(tempfile.gettempdir()) / "meeting-chapter-bookmarks-evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    app = None
    offline_app = None

    with tempfile.TemporaryDirectory(prefix="meeting-chapter-bookmarks-smoke-") as temporary:
        temp_dir = Path(temporary)
        audio_data_dir = temp_dir / "audio-meeting-data"
        audio_path = seed_meeting(audio_data_dir, with_audio=True)
        assert audio_path is not None
        expected_audio_hash = hashlib.sha256(audio_path.read_bytes()).hexdigest()
        expected_segments_hash = segment_content_hash({"segments": SEGMENTS})
        offline_data_dir = temp_dir / "offline-meeting-data"
        seed_meeting(offline_data_dir, with_audio=False)

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(audio_data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "audio-server.log"
        browser_errors: list[str] = []

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(30_000)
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
                wait_for_audio_meeting(page, 0)

                expected_markers = verify_audio_bookmarks(
                    page,
                    base_url,
                    audio_path,
                    expected_segments_hash,
                    expected_audio_hash,
                    evidence_dir,
                )

                stop_app(app)
                app = None
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                wait_for_audio_meeting(page, 2)
                wait_for_chapter_markers(base_url, expected_markers)
                assert_source_unchanged(
                    base_url, expected_segments_hash, audio_path, expected_audio_hash
                )

                for remaining in (expected_markers[1:], []):
                    current = chapter_markers(base_url)
                    marker_id = str(current[0]["id"])
                    page.locator(
                        f'#chapter-list .chapter-item[data-marker-id="{marker_id}"] '
                        '[data-chapter-action="delete"]'
                    ).click()
                    wait_for_markers(page, len(remaining))
                    wait_for_chapter_markers(base_url, remaining)
                    assert_source_unchanged(
                        base_url, expected_segments_hash, audio_path, expected_audio_hash
                    )
                assert chapter_markers(base_url) == [], "删除后会议章节列表未清空"

                stop_app(app)
                app = None
                offline_environment = os.environ.copy()
                offline_environment["MTS_DATA_DIR"] = str(offline_data_dir)
                offline_port = unused_port()
                offline_url = f"http://127.0.0.1:{offline_port}"
                offline_app = start_app(
                    offline_port, offline_environment, temp_dir / "offline-server.log"
                )
                wait_for_server(offline_app, offline_url)
                page.goto(offline_url, wait_until="networkidle")
                verify_offline_chapter(
                    page, offline_url, expected_segments_hash, evidence_dir
                )
                stop_app(offline_app)
                offline_app = None

                for server_log in (log_path, temp_dir / "offline-server.log"):
                    if "Traceback" in server_log.read_text(encoding="utf-8"):
                        raise AssertionError(f"服务日志发现异常：{server_log}")

                if browser_errors:
                    raise AssertionError(
                        "浏览器发现 console.error、页面异常或 HTTP 5xx：\n"
                        + "\n".join(browser_errors)
                    )
            finally:
                if app is not None:
                    stop_app(app)
                if offline_app is not None:
                    stop_app(offline_app)
                context.close()
                browser.close()

    print(
        "通过：会议章节书签创建、重命名、跳转、刷新及服务重启持久化、删除清空，"
        "以及无录音转写定位。截图："
        f"{evidence_dir}"
    )


if __name__ == "__main__":
    run()
