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
    data_dir: Path,
    segments: list[dict[str, object]] | None = None,
    audio_available: bool = True,
) -> Iterator[str]:
    """通过正式 CLI 启动工作台，并恢复一场带转写数据的会议。"""
    data_dir.mkdir(parents=True, exist_ok=True)
    audio_name = "audio-0123456789abcdef0123456789abcdef.wav"
    if audio_available:
        _write_silent_audio(data_dir / audio_name)
    (data_dir / "transcript.json").write_text(
        json.dumps(
            {
                "segments": SEGMENTS if segments is None else segments,
                "speakers": ["甲方", "乙方"],
                "speaker_colors": {},
                "audio_source": audio_name if audio_available else None,
                "audio_duration": 11.0 if audio_available else None,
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


def test_timestamp_click_starts_play_before_metadata_is_ready(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data") as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.evaluate("""() => {
                const player = document.querySelector('#audio-player');
                window.timestampPlayCalls = [];
                window.timestampMetadataReady = false;
                Object.defineProperty(player, 'readyState', {
                    configurable: true,
                    get: () => 0,
                });
                player.play = () => {
                    window.timestampPlayCalls.push(!window.timestampMetadataReady);
                    return Promise.resolve();
                };
            }""")

            page.locator('#segment-list .segment[data-index="1"] .segment-time').click()
            assert page.evaluate("window.timestampPlayCalls") == [True]
            page.evaluate("""() => {
                window.timestampMetadataReady = true;
                document.querySelector('#audio-player').dispatchEvent(new Event('loadedmetadata'));
            }""")
            page.wait_for_function(
                "Math.abs(document.querySelector('#audio-player').currentTime - 1) < 0.25"
            )
        finally:
            browser.close()


def test_timestamp_click_reports_media_error_and_cleans_pending_seek(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data") as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.evaluate("""() => {
                const player = document.querySelector('#audio-player');
                const addEventListener = player.addEventListener.bind(player);
                const removeEventListener = player.removeEventListener.bind(player);
                window.timestampSeekListeners = {
                    loadedmetadata: new Set(),
                    error: new Set(),
                };
                Object.defineProperty(player, 'readyState', {
                    configurable: true,
                    get: () => 0,
                });
                player.addEventListener = (type, listener, options) => {
                    if (type in window.timestampSeekListeners) {
                        window.timestampSeekListeners[type].add(listener);
                    }
                    return addEventListener(type, listener, options);
                };
                player.removeEventListener = (type, listener, options) => {
                    if (type in window.timestampSeekListeners) {
                        window.timestampSeekListeners[type].delete(listener);
                    }
                    return removeEventListener(type, listener, options);
                };
                player.play = () => Promise.resolve();
            }""")

            page.locator('#segment-list .segment[data-index="1"] .segment-time').click()
            assert page.evaluate(
                "Object.fromEntries(Object.entries(window.timestampSeekListeners).map(([key, listeners]) => [key, listeners.size]))"
            ) == {"loadedmetadata": 1, "error": 1}
            page.evaluate("document.querySelector('#audio-player').dispatchEvent(new Event('error'))")
            assert "录音加载失败，无法定位播放" in page.locator("#status").inner_text()
            assert page.evaluate(
                "Object.fromEntries(Object.entries(window.timestampSeekListeners).map(([key, listeners]) => [key, listeners.size]))"
            ) == {"loadedmetadata": 0, "error": 0}

            page.evaluate("""() => {
                const player = document.querySelector('#audio-player');
                Object.defineProperty(player, 'readyState', {
                    configurable: true,
                    get: () => 1,
                });
            }""")
            page.locator('#segment-list .segment[data-index="2"] .segment-time').click()
            page.wait_for_function(
                "Math.abs(document.querySelector('#audio-player').currentTime - 4) < 0.25"
            )
            assert page.evaluate(
                "Object.fromEntries(Object.entries(window.timestampSeekListeners).map(([key, listeners]) => [key, listeners.size]))"
            ) == {"loadedmetadata": 0, "error": 0}
        finally:
            browser.close()


def test_segment_loop_wraps_at_boundary_and_resets_after_refresh(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data") as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.wait_for_function(
                "document.querySelector('#audio-player').readyState >= 1 "
                "&& document.querySelector('#audio-player').duration > 5"
            )

            loop_button = page.locator(
                '#segment-list .segment[data-index="1"] [data-action="loop"]'
            )
            loop_button.click()
            page.wait_for_function(
                "document.querySelector('#segment-loop-toggle').getAttribute('aria-pressed') "
                "=== 'true'"
            )
            assert loop_button.get_attribute("aria-pressed") == "true"
            assert "段落循环：" in page.locator("#segment-loop-status").inner_text()
            page.wait_for_function(
                "document.querySelector('#audio-player').currentTime >= 1 "
                "&& document.querySelector('#audio-player').currentTime < 1.5 "
                "&& !document.querySelector('#audio-player').paused"
            )
            page.wait_for_function(
                "document.querySelector('#audio-player').currentTime >= 3.5"
            )
            page.wait_for_function(
                "document.querySelector('#audio-player').currentTime >= 1 "
                "&& document.querySelector('#audio-player').currentTime < 1.5"
            )
            assert page.locator("#segment-loop-toggle").get_attribute("aria-pressed") == "true"

            transcript = page.request.get(f"{base_url}/api/transcript").json()
            assert transcript["segments"] == SEGMENTS

            page.reload()
            page.locator("#segment-list .segment").first.wait_for()
            assert page.locator("#segment-loop-toggle").get_attribute("aria-pressed") == "false"
            assert page.locator("#segment-loop-status").inner_text() == "段落循环已关闭"
            assert page.locator(
                '#segment-list .segment[data-index="1"] [data-action="loop"]'
            ).get_attribute("aria-pressed") == "false"
        finally:
            browser.close()


def test_segment_loop_previous_next_change_loop_boundary(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data") as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.wait_for_function(
                "document.querySelector('#audio-player').readyState >= 1 "
                "&& document.querySelector('#audio-player').duration > 5"
            )

            first_loop = page.locator(
                '#segment-list .segment[data-index="0"] [data-action="loop"]'
            )
            third_loop = page.locator(
                '#segment-list .segment[data-index="2"] [data-action="loop"]'
            )

            def loop_state() -> dict[str, object]:
                return page.evaluate(
                    """() => ({
                        buttons: [...document.querySelectorAll('#segment-list [data-action="loop"]')]
                            .map(button => button.getAttribute('aria-pressed')),
                        toggle: document.querySelector('#segment-loop-toggle').getAttribute('aria-pressed'),
                        status: document.querySelector('#segment-loop-status').innerText,
                        currentTime: document.querySelector('#audio-player').currentTime,
                    })"""
                )

            first_loop.click()
            assert first_loop.get_attribute("aria-pressed") == "true"

            third_loop.click()
            state = loop_state()
            assert state["buttons"][0] == "false"
            assert state["buttons"][2] == "true"
            assert state["toggle"] == "true"
            third_loop_status = state["status"]
            assert state["currentTime"] == pytest.approx(4.0, abs=0.25)

            page.locator("#previous-segment").click()
            state = loop_state()
            assert state["toggle"] == "true"
            assert state["buttons"][2] == "false"
            assert state["buttons"][1] == "true"
            assert state["status"] != third_loop_status
            assert state["currentTime"] == pytest.approx(1.0, abs=0.25)

            page.locator("#next-segment").click()
            state = loop_state()
            assert state["toggle"] == "true"
            assert state["buttons"][2] == "true"
            assert state["status"] == third_loop_status
            assert state["currentTime"] == pytest.approx(4.0, abs=0.25)

            page.locator("#exit-segment-loop").click()
            assert page.locator("#segment-loop-toggle").get_attribute("aria-pressed") == "false"
            assert third_loop.get_attribute("aria-pressed") == "false"
            assert page.locator("#segment-loop-status").inner_text() == "段落循环已关闭"
        finally:
            browser.close()


def test_segment_loop_controls_are_disabled_without_meeting_audio(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with (
        _run_real_app(tmp_path / "meeting-data", audio_available=False) as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()

            assert page.locator("#previous-segment").is_disabled()
            assert page.locator("#segment-loop-toggle").is_disabled()
            assert page.locator("#next-segment").is_disabled()
            assert page.locator(
                '#segment-list .segment[data-index="0"] [data-action="loop"]'
            ).is_disabled()
            assert "没有可播放的录音" in page.locator("#segment-loop-status").inner_text()
            assert page.locator("#segment-loop-toggle").get_attribute("aria-pressed") == "false"
        finally:
            browser.close()


def test_segment_loop_clears_when_switching_to_meeting_without_audio(
    tmp_path: Path,
) -> None:
    playwright = _load_playwright()
    data_dir = tmp_path / "meeting-data"
    no_audio_meeting_id = "b" * 32
    no_audio_meeting_dir = data_dir / "meetings" / no_audio_meeting_id
    no_audio_meeting_dir.mkdir(parents=True)
    (no_audio_meeting_dir / "transcript.json").write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "start": 0.0,
                        "end": 1.0,
                        "text": "NoAudioLoopMarker 会议记录。",
                        "speaker": "周宁",
                    }
                ],
                "speakers": ["周宁"],
                "speaker_colors": {},
                "meeting_name": "无录音循环会议",
                "meeting_date": "2026-04-11",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with (
        _run_real_app(data_dir) as base_url,
        playwright.sync_playwright() as runtime,
    ):
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.wait_for_function(
                "document.querySelector('#audio-player').readyState >= 1 "
                "&& document.querySelector('#audio-player').duration > 5"
            )
            page.locator("#meeting-search-meeting option").filter(
                has_text="无录音循环会议"
            ).wait_for(state="attached")

            loop_button = page.locator(
                '#segment-list .segment[data-index="1"] [data-action="loop"]'
            )
            loop_button.click()
            page.wait_for_function(
                "document.querySelector('#segment-loop-toggle').getAttribute('aria-pressed') "
                "=== 'true'"
            )

            page.locator("#meeting-search-meeting").select_option(no_audio_meeting_id)
            page.locator("#meeting-search-query").fill("NoAudioLoopMarker")
            page.wait_for_function(
                "document.querySelector('#meeting-search-results').textContent.includes("
                "'NoAudioLoopMarker')"
            )
            page.locator("#meeting-search-results .meeting-search-result").first.click()
            page.wait_for_function(
                "document.querySelector('#meeting-search-status').textContent.includes("
                "'没有可播放的录音')"
            )
            page.wait_for_function(
                "document.querySelector('#segment-loop-toggle').disabled "
                "&& document.querySelector('#segment-loop-toggle').getAttribute('aria-pressed') === 'false' "
                "&& document.querySelector('#segment-loop-status').textContent.includes('没有可播放的录音')"
            )

            assert page.locator("#previous-segment").is_disabled()
            assert page.locator("#next-segment").is_disabled()
            assert page.locator(
                '#segment-list .segment[data-index="0"] [data-action="loop"]'
            ).is_disabled()
            assert "NoAudioLoopMarker" in page.locator(
                '#segment-list .segment[data-index="0"]'
            ).inner_text()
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
