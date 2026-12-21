"""Exercise speaker merge through the running application in Chromium."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]
WAV_FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"
SEGMENTS = [
    {
        "start": 0.25,
        "end": 1.5,
        "text": "源发言第一段",
        "speaker": "发言人甲",
        "translation": "",
        "translation_language": "",
    },
    {
        "start": 1.6,
        "end": 3.0,
        "text": "目标发言第一段",
        "speaker": "发言人乙",
        "translation": "",
        "translation_language": "",
    },
    {
        "start": 4.0,
        "end": 5.25,
        "text": "源发言第二段",
        "speaker": "发言人甲",
        "translation": "",
        "translation_language": "",
    },
    {
        "start": 6.0,
        "end": 7.0,
        "text": "第三位发言人的内容",
        "speaker": "发言人丙",
        "translation": "",
        "translation_language": "",
    },
]


def _write_meeting(data_dir: Path) -> None:
    data_dir.mkdir(parents=True)
    audio_name = "audio-0123456789abcdef0123456789abcdef.wav"
    shutil.copyfile(WAV_FIXTURE, data_dir / audio_name)
    record = {
        "segments": SEGMENTS,
        "speakers": ["发言人甲", "发言人乙", "发言人丙"],
        "speaker_colors": {},
        "audio_source": audio_name,
        "audio_duration": 11.0,
        "meeting_name": "发言人合并浏览器冒烟.wav",
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _unused_port() -> int:
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        return int(reservation.getsockname()[1])


def _start_app(port: int, data_dir: Path) -> subprocess.Popen[bytes]:
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meeting_transcript_studio.cli",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env={
            **os.environ,
            "MTS_DATA_DIR": str(data_dir),
            "PYTHONUNBUFFERED": "1",
        },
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
                    return process
        except (OSError, URLError):
            time.sleep(0.05)
    _stop_app(process)
    raise RuntimeError("等待会议转写工作台启动超时")


def _stop_app(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _restart_app(
    process: subprocess.Popen[bytes], port: int, data_dir: Path
) -> subprocess.Popen[bytes]:
    _stop_app(process)
    return _start_app(port, data_dir)


def _get_transcript(base_url: str) -> dict[str, object]:
    with urlopen(f"{base_url}/api/transcript", timeout=10) as response:
        return json.loads(response.read())


def _total_speaker_duration(record: dict[str, object]) -> float:
    stats = record["speaker_stats"]
    assert isinstance(stats, list)
    return sum(float(row["duration_seconds"]) for row in stats)


def _assert_audio_is_playable(page: object) -> None:
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return player
            && player.readyState >= HTMLMediaElement.HAVE_FUTURE_DATA
            && Number.isFinite(player.duration)
            && player.duration > 0
            && player.error === null;
        }"""
    )
    started = page.locator("#audio-player").evaluate(
        """async player => {
          player.currentTime = 0.1;
          player.muted = true;
          await player.play();
          return !player.paused;
        }"""
    )
    assert started is True
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return !player.paused && player.currentTime > 0.2;
        }"""
    )
    page.locator("#audio-player").evaluate(
        "player => { player.pause(); player.muted = false; player.currentTime = 0; }"
    )


def test_speaker_merge_browser_workflow_persists_across_refresh_and_restart(
    tmp_path: Path,
) -> None:
    require_browser = os.environ.get("MTS_REQUIRE_BROWSER_SMOKE") == "1"
    if require_browser:
        try:
            import playwright.sync_api as playwright
        except ModuleNotFoundError as error:
            pytest.fail(f"缺少 browser-smoke 依赖，无法完成真实浏览器验证：{error}")
    else:
        playwright = pytest.importorskip(
            "playwright.sync_api", reason="安装 browser-smoke 依赖后运行发言人合并浏览器验证"
        )
    data_dir = tmp_path / "meeting-data"
    _write_meeting(data_dir)
    port = _unused_port()
    base_url = f"http://127.0.0.1:{port}"
    process = _start_app(port, data_dir)
    browser = None

    try:
        with playwright.sync_playwright() as runtime, ExitStack() as cleanup:
            try:
                browser = runtime.chromium.launch(headless=True)
            except playwright.Error as error:
                if require_browser:
                    pytest.fail(f"无法启动 Playwright Chromium，不能跳过真实浏览器验证：{error}")
                pytest.skip(f"未安装 Playwright Chromium：{error}")
            cleanup.callback(browser.close)

            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(15_000)
            console_errors: list[str] = []
            page_errors: list[str] = []
            server_errors: list[str] = []
            transcription_requests: list[str] = []
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "response",
                lambda response: server_errors.append(
                    f"{response.status} {response.url}"
                )
                if response.status >= 500
                else None,
            )
            page.on(
                "request",
                lambda request: transcription_requests.append(request.url)
                if request.method == "POST"
                and request.url.split("?", 1)[0].endswith("/api/transcribe")
                else None,
            )

            original = _get_transcript(base_url)
            assert original["audio_available"] is True
            original_total_duration = _total_speaker_duration(original)

            page.goto(base_url, wait_until="networkidle")
            page.locator('#segment-list .segment[data-index="3"]').wait_for()
            _assert_audio_is_playable(page)

            page.locator("#speaker-merge-source").select_option("发言人甲")
            page.locator("#speaker-merge-target").select_option("发言人乙")
            page.locator("#preview-speaker-merge").click()
            preview = page.locator("#speaker-merge-preview")
            preview.wait_for(state="visible")
            page.locator("#speaker-merge-segments .speaker-merge-segment-time").first.wait_for()
            preview_text = preview.inner_text()
            assert "源发言第一段" in preview_text
            assert "源发言第二段" in preview_text
            assert "2" in page.locator("#speaker-merge-status").inner_text()
            page.locator(".speaker-merge-segment-time").first.click()
            page.wait_for_function(
                """() => {
                  const player = document.querySelector('#audio-player');
                  const location = document.querySelector('#playback-location');
                  const row = document.querySelector('#segment-list .segment[data-index="0"]');
                  return player.currentTime >= 0.25
                    && location.textContent.includes('源发言第一段')
                    && row?.classList.contains('is-playing');
                }"""
            )
            page.locator("#audio-player").evaluate(
                "player => { player.pause(); player.currentTime = 0; }"
            )
            page.wait_for_function(
                """() => {
                  const player = document.querySelector('#audio-player');
                  return !player.seeking && player.currentTime === 0;
                }"""
            )
            after_preview = _get_transcript(base_url)
            assert after_preview["speakers"] == original["speakers"]
            assert after_preview["segments"] == original["segments"]

            page.locator("#cancel-speaker-merge").click()
            preview.wait_for(state="hidden")
            after_cancel = _get_transcript(base_url)
            assert after_cancel["speakers"] == original["speakers"]
            assert after_cancel["segments"] == original["segments"]

            page.locator("#preview-speaker-merge").click()
            preview.wait_for(state="visible")
            page.locator("#speaker-merge-segments .speaker-merge-segment-time").first.wait_for()
            page.locator("#confirm-speaker-merge").click()
            page.wait_for_function(
                """() => {
                  const source = document.querySelector('[data-speaker-stat="发言人甲"]');
                  const target = document.querySelector('[data-speaker-stat="发言人乙"]');
                  return !source && Boolean(target);
                }"""
            )

            merged = _get_transcript(base_url)
            assert merged["speakers"] == ["发言人乙", "发言人丙"]
            assert [segment["speaker"] for segment in merged["segments"]] == [
                "发言人乙",
                "发言人乙",
                "发言人乙",
                "发言人丙",
            ]
            assert _total_speaker_duration(merged) == pytest.approx(
                original_total_duration
            )
            assert sum(
                float(segment["end"]) - float(segment["start"])
                for segment in merged["segments"]
            ) == pytest.approx(original_total_duration)
            assert all(
                segment["start"] == original_segment["start"]
                and segment["end"] == original_segment["end"]
                and segment["text"] == original_segment["text"]
                for segment, original_segment in zip(
                    merged["segments"], original["segments"], strict=True
                )
            )

            page.locator("#speaker-filter").select_option("speaker:发言人乙")
            visible_segments = page.locator("#segment-list .segment:not([hidden])")
            assert visible_segments.count() == 3
            visible_text = [
                visible_segments.nth(index).inner_text()
                for index in range(visible_segments.count())
            ]
            assert any("源发言第一段" in text for text in visible_text)
            assert any("源发言第二段" in text for text in visible_text)
            assert any("目标发言第一段" in text for text in visible_text)
            assert all("第三位发言人" not in text for text in visible_text)
            assert page.locator("#speaker-filter option[value='speaker:发言人甲']").count() == 0

            target_stat = page.locator('.speaker-stat-item[data-speaker-stat="发言人乙"]')
            assert "轮次 3" in target_stat.inner_text()
            assert "时长 3.90秒" in target_stat.inner_text()
            page.locator("#audio-player").evaluate(
                """player => {
                  player.dataset.statSeekingTime = '';
                  player.addEventListener('seeking', () => {
                    player.dataset.statSeekingTime = String(player.currentTime);
                  }, { once: true });
                }"""
            )
            target_stat.click()
            page.wait_for_function(
                """() => {
                  const player = document.querySelector('#audio-player');
                  const row = document.querySelector('#segment-list .segment[data-index="0"]');
                  return player.dataset.statSeekingTime !== ''
                    && row?.classList.contains('is-stat-target');
                }"""
            )
            assert float(
                page.locator("#audio-player").get_attribute("data-stat-seeking-time") or "nan"
            ) == pytest.approx(0.25, abs=0.1)

            page.locator("#export-format").select_option("json")
            with page.expect_download() as download_info:
                page.locator(".export-button").click()
            download = download_info.value
            assert download.suggested_filename == "会议记录.json"
            export_path = tmp_path / download.suggested_filename
            download.save_as(export_path)
            exported = json.loads(export_path.read_text(encoding="utf-8"))
            assert exported == merged["segments"]

            page.reload(wait_until="networkidle")
            page.locator('.speaker-stat-item[data-speaker-stat="发言人乙"]').wait_for()
            refreshed = _get_transcript(base_url)
            assert refreshed["speakers"] == merged["speakers"]
            assert refreshed["segments"] == merged["segments"]
            assert "轮次 3" in page.locator(
                '.speaker-stat-item[data-speaker-stat="发言人乙"]'
            ).inner_text()

            process = _restart_app(process, port, data_dir)
            page.goto(base_url, wait_until="networkidle")
            page.locator('.speaker-stat-item[data-speaker-stat="发言人乙"]').wait_for()
            restarted = _get_transcript(base_url)
            _assert_audio_is_playable(page)
            assert restarted["audio_available"] is True
            assert restarted["speakers"] == merged["speakers"]
            assert restarted["segments"] == merged["segments"]
            assert "轮次 3" in page.locator(
                '.speaker-stat-item[data-speaker-stat="发言人乙"]'
            ).inner_text()
            assert console_errors == []
            assert page_errors == []
            assert server_errors == []
            assert transcription_requests == []
    finally:
        _stop_app(process)
