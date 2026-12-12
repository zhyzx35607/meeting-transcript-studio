"""通过真实浏览器验证批量纠词、重开、字幕导出和片段回听。

脚本在临时数据目录中载入一份已转写会议和随附 WAV 录音，不调用语音识别。
运行前安装浏览器冒烟依赖并准备 Chromium：
    uv sync --extra browser-smoke
    uv run playwright install chromium
    uv run python scripts/smoke_terminology_correction.py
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
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
ORIGINAL_SEGMENTS = [
    {"start": 0.4, "end": 2.2, "text": "Orion 产品路线已确认。", "speaker": "林青"},
    {
        "start": 3.0,
        "end": 5.4,
        "text": "Orion 团队收到反馈，Orion 计划下月发布。",
        "speaker": "周宁",
    },
    {"start": 7.0, "end": 9.5, "text": "项目组将在周五复盘。", "speaker": "林青"},
]
CORRECTED_SEGMENTS = [
    {"start": 0.4, "end": 2.2, "text": "天枢 产品路线已确认。", "speaker": "林青"},
    {
        "start": 3.0,
        "end": 5.4,
        "text": "天枢 团队收到反馈，Orion 计划下月发布。",
        "speaker": "周宁",
    },
    {"start": 7.0, "end": 9.5, "text": "项目组将在周五复盘。", "speaker": "林青"},
]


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


def prepare_saved_meeting(data_dir: Path) -> None:
    media_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(RECORDING, data_dir / media_name)
    record = {
        "segments": ORIGINAL_SEGMENTS,
        "chapter_markers": [],
        "speakers": ["林青", "周宁"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": media_name,
        "audio_duration": 11.0,
        "meeting_name": "产品路线评审.wav",
        "meeting_date": "2026-12-11",
        "minutes_summary": "",
        "topic_chapters": None,
        "topic_chapters_generated": False,
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def verify_editor_correction(page: Page) -> None:
    page.goto(page.url, wait_until="networkidle")
    page.wait_for_function("document.querySelectorAll('#segment-list .segment').length === 3")
    assert page.locator("#file-name").inner_text() == "产品路线评审.wav"

    page.locator("#replace-find").fill("Orion")
    page.locator("#replace-with").fill("天枢")
    page.locator("#preview-replacement").click()
    page.wait_for_function("document.querySelectorAll('#correction-preview .replacement-row').length === 3")

    rows = page.locator("#correction-preview .replacement-row")
    assert rows.count() == 3, "预览应列出三处 Orion 命中。"
    assert "原文：Orion 产品路线已确认。" in rows.nth(0).inner_text()
    assert "修订：天枢 产品路线已确认。" in rows.nth(0).inner_text()
    assert "修订：天枢 团队收到反馈，Orion 计划下月发布。" in rows.nth(1).inner_text()
    assert "原文：Orion 团队收到反馈，Orion 计划下月发布。" in rows.nth(2).inner_text()
    assert "修订：Orion 团队收到反馈，天枢 计划下月发布。" in rows.nth(2).inner_text()

    rows.nth(1).locator(".replacement-seek").click()
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return Math.abs(player.currentTime - 3) < 0.5 && !player.paused;
        }""",
        timeout=15_000,
    )

    row_label = rows.nth(2).locator("label.replacement-copy")
    row_checkbox = rows.nth(2).locator("input[data-match-id]")
    row_label.click()
    assert not row_checkbox.is_checked(), "点击命中原文应取消该处勾选。"
    row_label.click()
    assert row_checkbox.is_checked(), "再次点击命中预览应恢复该处勾选。"
    rows.nth(2).locator("input[data-match-id]").uncheck()
    page.locator("#apply-corrections").click()
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('已修正 2 处')"
    )


def verify_saved_record(base_url: str) -> None:
    with urllib.request.urlopen(f"{base_url}/api/transcript", timeout=10) as response:
        record = json.loads(response.read())
    saved_core = [
        {key: segment[key] for key in ("start", "end", "speaker", "text")}
        for segment in record["segments"]
    ]
    assert saved_core == CORRECTED_SEGMENTS, "保存后的文本、时间戳或说话人信息不符。"
    assert record["can_undo"] is True, "重开前应保留撤销记录。"


def verify_reopen_and_audio(page: Page) -> None:
    page.reload(wait_until="networkidle")
    page.wait_for_function(
        """() => document.querySelectorAll('#segment-list .segment').length === 3
          && document.querySelector('#segment-list .segment[data-index="0"] .segment-text')
            ?.textContent.includes('天枢 产品路线已确认')"""
    )
    assert page.locator("#undo-correction").is_enabled(), "重开后应仍能撤销这次批量修正。"

    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1 && document.querySelector('#audio-player').duration > 0",
        timeout=30_000,
    )
    player = page.locator("#audio-player")
    page.locator(
        '#segment-list .segment[data-index="1"] .segment-time[data-action="seek"]'
    ).click()
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return Math.abs(player.currentTime - 3) < 1
            && !player.paused
            && !document.querySelector('#playback-location').hidden;
        }""",
        timeout=15_000,
    )
    actual_time = player.evaluate("element => element.currentTime")
    assert abs(actual_time - 3.0) < 1, f"片段播放定位错误：{actual_time} 秒。"
    assert page.locator("#playback-location-text").inner_text() == CORRECTED_SEGMENTS[1]["text"]


def verify_srt_export(page: Page, downloads_dir: Path) -> None:
    page.locator("#export-format").select_option("srt")
    with page.expect_download(timeout=30_000) as download_event:
        page.locator(".export-button").click()
    srt_path = downloads_dir / "transcript.srt"
    download_event.value.save_as(srt_path)
    srt = srt_path.read_text(encoding="utf-8")

    expected_cues = [
        "00:00:00,400 --> 00:00:02,200\n林青：天枢 产品路线已确认。",
        "00:00:03,000 --> 00:00:05,400\n周宁：天枢 团队收到反馈，Orion 计划下月发布。",
        "00:00:07,000 --> 00:00:09,500\n林青：项目组将在周五复盘。",
    ]
    for cue in expected_cues:
        assert cue in srt, f"SRT 内容或时间码不符：{cue}"
    assert srt.count(" --> ") == len(CORRECTED_SEGMENTS), "SRT 片段数量有误。"


def verify_vtt_export(page: Page, downloads_dir: Path) -> None:
    page.locator("#export-format").select_option("vtt")
    with page.expect_download(timeout=30_000) as download_event:
        page.locator(".export-button").click()
    vtt_path = downloads_dir / "transcript.vtt"
    download_event.value.save_as(vtt_path)
    vtt = vtt_path.read_text(encoding="utf-8")

    expected_cues = [
        "00:00:00.400 --> 00:00:02.200\n林青：天枢 产品路线已确认。",
        "00:00:03.000 --> 00:00:05.400\n周宁：天枢 团队收到反馈，Orion 计划下月发布。",
        "00:00:07.000 --> 00:00:09.500\n林青：项目组将在周五复盘。",
    ]
    assert vtt.startswith("WEBVTT\n\n"), "VTT 文件缺少标准头部。"
    for cue in expected_cues:
        assert cue in vtt, f"VTT 内容或时间码不符：{cue}"
    assert vtt.count(" --> ") == len(CORRECTED_SEGMENTS), "VTT 片段数量有误。"


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到随附冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 并执行 `uv run playwright install chromium`。"
        ) from error

    with tempfile.TemporaryDirectory(
        prefix="meeting-terminology-correction-smoke-", dir=ROOT
    ) as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        downloads_dir = temp_dir / "downloads"
        data_dir.mkdir()
        downloads_dir.mkdir()
        prepare_saved_meeting(data_dir)

        environment = os.environ.copy()
        environment["TMPDIR"] = str(temp_dir)
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                verify_editor_correction(page)
                verify_saved_record(base_url)

                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                verify_reopen_and_audio(page)
                verify_srt_export(page, downloads_dir)
                verify_vtt_export(page, downloads_dir)
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()

    print("批量纠词浏览器冒烟验证通过：排除命中、保存重开、SRT/VTT 时间轴和片段回听均已核对。")


if __name__ == "__main__":
    run()
