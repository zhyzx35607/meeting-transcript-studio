"""Run a focused real-browser smoke test for transcript chapter markers.

Install the optional browser dependency and Chromium once with:
    uv sync --extra browser-smoke
    uv run playwright install chromium

Run from the repository root with:
    uv run python scripts/smoke_chapter_markers.py

This uses a pre-seeded transcript and a real WAV fixture, so it does not need
to download or run a transcription model.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from smoke_transcript_search import (
    ROOT,
    start_app,
    stop_app,
    unused_port,
    verify_manual_chapter_markers,
    wait_for_server,
)


def prepare_meeting(data_dir: Path) -> None:
    data_dir.mkdir(parents=True)
    audio_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(ROOT / "tests" / "fixtures" / "short.wav", data_dir / audio_name)
    transcript = {
        "segments": [
            {"start": 0.0, "end": 3.8, "text": "这是一个会议开场。"},
            {"start": 4.0, "end": 7.0, "text": "接下来讨论预算与阶段目标。"},
            {"start": 7.2, "end": 10.8, "text": "最后介绍发布计划和交付安排。"},
        ],
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": ["发言人 1"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": 11.0,
        "meeting_name": "章节浏览器冒烟.wav",
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def run() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 并执行 `uv run playwright install chromium`。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="chapter-markers-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        prepare_meeting(data_dir)
        downloads = temp_dir / "downloads"
        downloads.mkdir()

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        app = None

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.set_default_timeout(30_000)
                app = start_app(port, environment, temp_dir / "server.log")
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_function(
                    "document.querySelectorAll('#segment-list .segment').length === 3"
                )
                page.wait_for_function(
                    "document.querySelector('#audio-player').readyState >= 1"
                )

                page.locator('.segment[data-index="1"] .segment-text').click()
                page.wait_for_function(
                    """() => {
                      const player = document.querySelector('#audio-player');
                      const row = document.querySelector('#segment-list .segment[data-index="1"]');
                      return Math.abs(player.currentTime - 4) < 0.1
                        && row?.classList.contains('is-playing');
                    }""",
                    timeout=10_000,
                )

                verify_manual_chapter_markers(page, base_url, downloads)
                print(
                    "Chapter marker Chromium smoke passed: transcript seek, chapter "
                    "CRUD/persistence/seek, and Markdown export."
                )
            finally:
                if "context" in locals():
                    context.close()
                browser.close()
                if app is not None:
                    stop_app(app)


if __name__ == "__main__":
    run()
