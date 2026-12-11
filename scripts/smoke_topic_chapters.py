"""用真实转写和 Chromium 验证议题章节生成、编辑与回听定位。

运行前安装浏览器冒烟依赖和 Chromium：
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv sync --locked --extra browser-smoke
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv run playwright install chromium
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv run python scripts/smoke_topic_chapters.py

脚本启动实际网页服务、上传原创录音并调用 faster-whisper，不使用预置转写或 mock。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from smoke_transcript_search import (
    RECORDING,
    start_app,
    stop_app,
    transcript_segments,
    unused_port,
    verify_topic_chapters,
    wait_for_segments,
    wait_for_server,
)


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到原创冒烟录音：{RECORDING}")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请安装 browser-smoke 依赖并运行 `uv run playwright install chromium`。"
        ) from error

    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="topic-chapters-smoke-") as temporary:
        temporary_path = Path(temporary)
        environment = os.environ.copy()
        environment.update(
            {
                "MTS_DATA_DIR": str(temporary_path / "meeting-data"),
                "MTS_MODEL_CACHE": os.environ.get(
                    "MTS_MODEL_CACHE", str(temporary_path / "models")
                ),
                "MTS_LANGUAGE": "en",
                "MTS_MODEL": "tiny.en",
            }
        )

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_default_timeout(30_000)
                app = start_app(port, environment, temporary_path / "server.log")
                try:
                    wait_for_server(app, base_url)
                    page.goto(base_url, wait_until="networkidle")
                    page.locator("#file-input").set_input_files(RECORDING)
                    wait_for_segments(page)
                    segments = transcript_segments(base_url)
                    if not segments:
                        raise AssertionError("真实录音没有生成转写片段")

                    verify_topic_chapters(page, base_url, segments)
                    print(
                        f"议题章节 Chromium 冒烟通过：真实转写 {len(segments)} 段，"
                        "章节生成、增删改、持久化和逐章回听定位均通过。"
                    )
                finally:
                    stop_app(app)
            finally:
                browser.close()


if __name__ == "__main__":
    run()
