"""真实工作台中发言统计展示及定位冒烟验证。"""

from __future__ import annotations

import importlib
import json
import os
import socket
import subprocess
import sys
import time
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]
SEGMENTS = [
    {"start": 0.0, "end": 1.0, "text": "甲方介绍议题", "speaker": "甲方"},
    {"start": 1.0, "end": 4.0, "text": "乙方说明背景", "speaker": "乙方"},
    {"start": 4.0, "end": 6.0, "text": "甲方补充方案", "speaker": "甲方"},
    {"start": 6.0, "end": 8.0, "text": "乙方提出建议", "speaker": "乙方"},
    {"start": 8.0, "end": 9.0, "text": "甲方确认安排", "speaker": "甲方"},
    {"start": 9.0, "end": 10.0, "text": "总结", "speaker": None},
]


def _write_silent_audio(path: Path) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(bytes(16000 * 11 * 2))


def _load_playwright():
    try:
        return importlib.import_module("playwright.sync_api")
    except ImportError as error:
        if os.environ.get("MTS_REQUIRE_BROWSER_SMOKE") == "1":
            pytest.fail(f"缺少 browser-smoke 依赖，无法完成真实浏览器验证：{error}")
        pytest.skip("安装 browser-smoke 依赖后运行浏览器验证")


def _launch_browser(playwright, runtime):
    try:
        return runtime.chromium.launch(headless=True)
    except playwright.Error as error:
        if os.environ.get("MTS_REQUIRE_BROWSER_SMOKE") == "1":
            pytest.fail(f"未安装 Playwright Chromium，无法完成真实浏览器验证：{error}")
        pytest.skip(f"未安装 Playwright Chromium：{error}")


@contextmanager
def _run_real_app(
    data_dir: Path, segments: list[dict[str, object]] | None = None
) -> Iterator[str]:
    """通过正式 CLI 启动工作台，并用示例 WAV 恢复一场可回听的会议。"""
    data_dir.mkdir(parents=True, exist_ok=True)
    audio_name = "audio-0123456789abcdef0123456789abcdef.wav"
    _write_silent_audio(data_dir / audio_name)
    (data_dir / "transcript.json").write_text(
        json.dumps(
            {
                "segments": SEGMENTS if segments is None else segments,
                "speakers": ["甲方", "乙方"],
                "speaker_colors": {},
                "audio_source": audio_name,
                "audio_duration": 11.0,
                "meeting_name": "脱敏示例会议.wav",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    process = subprocess.Popen(
        [sys.executable, "-m", "meeting_transcript_studio.cli", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT,
        env={**os.environ, "MTS_DATA_DIR": str(data_dir), "PYTHONUNBUFFERED": "1"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("会议转写工作台未能启动")
        try:
            with urlopen(base_url, timeout=0.5) as response:
                if response.status == 200:
                    break
        except (OSError, URLError):
            time.sleep(0.05)
    else:
        process.terminate()
        process.wait(timeout=3)
        raise RuntimeError("等待会议转写工作台启动超时")
    try:
        yield base_url
    finally:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def test_live_app_serves_speaker_stats_for_saved_example(tmp_path: Path) -> None:
    with _run_real_app(tmp_path / "meeting-data") as base_url:
        with urlopen(f"{base_url}/api/transcript") as response:
            record = json.loads(response.read())
        stats = {row["speaker"]: row for row in record["speaker_stats"]}
        assert stats["甲方"]["count"] == 3
        assert stats["甲方"]["duration_seconds"] == 4.0
        assert stats["甲方"]["count_share"] == 0.5
        assert stats["乙方"]["duration_seconds"] == 5.0
        assert stats["乙方"]["duration_share"] == 0.5
        assert stats[None]["duration_share"] == 0.1
        assert record["audio_available"] is True
        with urlopen(base_url) as response:
            page = response.read().decode("utf-8")
        assert 'id="speaker-summary"' in page
        assert "发言统计与标注" in page
        assert "点击统计项可跳到该发言人的首段并定位录音" in page


def test_clicking_speaker_stat_seeks_to_first_matching_segment(tmp_path: Path) -> None:
    playwright = _load_playwright()
    segments = [dict(segment) for segment in SEGMENTS]
    segments[1]["speaker"] = " 乙方 "
    segments[3]["speaker"] = " 乙方 "
    with (
        _run_real_app(tmp_path / "meeting-data", segments) as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            console_errors = []
            page_errors = []
            server_errors = []
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "response",
                lambda response: server_errors.append(f"{response.status} {response.url}")
                if response.status >= 500
                else None,
            )
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            statistic = page.locator('.speaker-stat-item[data-speaker-stat="乙方"]')
            statistic.wait_for()
            transcript = page.request.get(f"{base_url}/api/transcript").json()
            assert transcript["meeting_name"] == "脱敏示例会议.wav"
            assert transcript["segments"] == segments
            assert page.get_by_text("会议纪要", exact=True).count() > 0
            assert page.get_by_text("会议记录", exact=True).count() > 0
            first_segment = page.locator('#segment-list .segment[data-index="0"]')
            assert "甲方介绍议题" in first_segment.inner_text()
            assert "时长 5.00秒" in statistic.inner_text()
            assert "轮次 2" in statistic.inner_text()
            assert "时长占比 50.0%" in statistic.inner_text()
            assert "轮次占比 33.3%" in statistic.inner_text()
            target_segment = page.locator('#segment-list .segment[data-index="1"]')
            page.locator("#speaker-filter").select_option(label="甲方")
            target_segment.wait_for(state="hidden")
            page.evaluate("""() => {
                const player = document.querySelector('#audio-player');
                player.addEventListener('seeked', () => {
                    window.speakerStatSeekTime = player.currentTime;
                }, { once: true });
            }""")
            statistic.click()
            assert page.locator("#speaker-filter").input_value() == "all"
            target_segment.wait_for(state="visible")
            assert "乙方说明背景" in target_segment.inner_text()
            page.wait_for_function("window.speakerStatSeekTime !== undefined")
            seek_time = page.evaluate("window.speakerStatSeekTime")
            assert abs(seek_time - 1) < 0.25
            assert console_errors == []
            assert page_errors == []
            assert server_errors == []
            evidence_dir = os.environ.get("MTS_SMOKE_EVIDENCE_DIR")
            screenshot_path = None
            if evidence_dir:
                screenshot = Path(evidence_dir) / "meeting-view-recovery.png"
                screenshot.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=screenshot, full_page=True)
                screenshot_path = str(screenshot)
            evidence = {
                "meeting": transcript["meeting_name"],
                "transcript": transcript["segments"],
                "speaker_stat": statistic.inner_text(),
                "located_segment": {
                    "index": 1,
                    "text": "乙方说明背景",
                    "start": 1.0,
                    "player_time": round(seek_time, 3),
                },
                "browser_errors": 0,
                "screenshot": screenshot_path,
            }
            print("SMOKE_EVIDENCE " + json.dumps(evidence, ensure_ascii=False, sort_keys=True))
        finally:
            browser.close()


def test_editing_saved_example_downloads_srt_and_webvtt(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data") as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page(accept_downloads=True)
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.locator('#segment-list [data-action="edit"]').first.click()
            page.locator('#segment-list [aria-label="校对第 1 段文字"]').fill("已保存的字幕文本")

            for format_name, extension, expected_timestamp in (
                ("srt", "srt", "00:00:00,000 --> 00:00:01,000"),
                ("vtt", "vtt", "00:00:00.000 --> 00:00:01.000"),
            ):
                page.locator("#export-format").select_option(format_name)
                with page.expect_download() as download_event:
                    page.locator(".export-button").click()
                download = download_event.value
                assert download.suggested_filename == f"会议记录.{extension}"
                path = tmp_path / download.suggested_filename
                download.save_as(path)
                content = path.read_text(encoding="utf-8")
                assert expected_timestamp in content
                assert "甲方：已保存的字幕文本" in content

            with urlopen(f"{base_url}/api/transcript") as response:
                saved = json.loads(response.read())
            assert saved["segments"][0]["text"] == "已保存的字幕文本"
            assert saved["segments"][0]["start"] == 0.0
            assert saved["segments"][0]["end"] == 1.0
            assert saved["segments"][0]["speaker"] == "甲方"
        finally:
            browser.close()
