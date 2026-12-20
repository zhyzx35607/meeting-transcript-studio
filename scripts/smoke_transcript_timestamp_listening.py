"""用本地录音验证转写时间戳点击后可立即回听。"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page, Route


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
TRANSCRIPT_FIXTURE = ROOT / "tests" / "fixtures" / "short-transcript.json"
MEETING_NAME = "时间戳试听冒烟"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def seed_meeting(data_dir: Path) -> tuple[str, dict[str, object], Path]:
    fixture = json.loads(TRANSCRIPT_FIXTURE.read_text(encoding="utf-8"))
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{meeting_id}.wav"
    audio_path = meeting_dir / audio_name
    shutil.copyfile(RECORDING, audio_path)
    segments = fixture["segments"]
    record: dict[str, object] = {
        "segments": segments,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": list(
            dict.fromkeys(segment["speaker"] for segment in segments if segment.get("speaker"))
        ),
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": fixture["audio_duration"],
        "meeting_name": MEETING_NAME,
        "meeting_date": "2026-12-20",
        "minutes_summary": "",
    }
    (meeting_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meeting_id, record, audio_path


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
        f"选择本地会议失败：{result}"
    )
    page.reload(wait_until="networkidle")


def wait_for_meeting(page: Page, expected_count: int) -> None:
    page.wait_for_function(
        "expected => document.querySelectorAll('#segment-list .segment').length === expected",
        arg=expected_count,
        timeout=15_000,
    )
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=15_000,
    )
    duration = float(page.locator("#audio-player").evaluate("player => player.duration"))
    assert duration > 0, f"本地录音时长无效：{duration}"


def verify_timestamp_click(
    page: Page,
    *,
    segment_index: int,
    expected_start: float,
    expected_text: str,
    screenshot_path: Path,
    description: str,
) -> dict[str, object]:
    player = page.locator("#audio-player")
    offset = player.evaluate(
        """(audio, target) => {
          audio.pause();
          const candidates = [audio.duration * 0.5, audio.duration * 0.8];
          const start = candidates.find(candidate => Math.abs(candidate - target) > 1);
          window.__timestampOffsetSeeked = null;
          audio.addEventListener('seeked', () => {
            window.__timestampOffsetSeeked = audio.currentTime;
          }, { once: true });
          audio.currentTime = start;
          return start;
        }""",
        expected_start,
    )
    page.wait_for_function(
        "offset => Math.abs(window.__timestampOffsetSeeked - offset) < 0.05",
        arg=offset,
        timeout=10_000,
    )
    player.evaluate(
        """audio => {
          window.__timestampSmoke = { seekedTime: null, playCount: 0 };
          audio.addEventListener('seeked', () => {
            window.__timestampSmoke = {
              seekedTime: audio.currentTime,
                playCount: window.__timestampSmoke.playCount,
              paused: audio.paused,
              duration: audio.duration,
              displayedText: document.querySelector('#playback-location-text').textContent,
              displayedTime: document.querySelector('#playback-location-time').textContent,
            };
          }, { once: true });
          audio.addEventListener('play', () => {
            window.__timestampSmoke.playCount += 1;
          }, { once: true });
        }"""
    )
    page.locator(f'.segment[data-index="{segment_index}"] .segment-time').click()
    page.wait_for_function(
        """() => {
          const audio = document.querySelector('#audio-player');
          const smoke = window.__timestampSmoke;
          return smoke?.seekedTime !== null && smoke?.playCount === 1 && !audio.paused
            && !document.querySelector('#playback-location').hidden;
        }""",
        timeout=10_000,
    )
    seeked_time = float(page.evaluate("window.__timestampSmoke.seekedTime"))
    assert abs(seeked_time - expected_start) <= 0.05, (
        f"{description}点击后定位不正确：{seeked_time} != {expected_start}"
    )
    playback_state = page.evaluate("window.__timestampSmoke")
    assert playback_state["displayedText"] == expected_text, (
        f"{description}未显示对应试听片段：{playback_state['displayedText']} != {expected_text}"
    )
    assert playback_state["paused"] is False, f"{description}点击后没有开始播放"
    assert playback_state["duration"] > expected_start, f"{description}媒体时长无效"
    page.screenshot(path=str(screenshot_path), full_page=True)
    return {
        "description": description,
        "segment_index": segment_index,
        "expected_start": expected_start,
        "current_time": round(seeked_time, 3),
        "displayed_time": playback_state["displayedTime"],
        "displayed_text": playback_state["displayedText"],
        "is_playing": not playback_state["paused"],
        "duration": round(playback_state["duration"], 3),
        "screenshot": str(screenshot_path),
    }


def run() -> Path:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到本地 WAV 夹具：{RECORDING}")
    if not TRANSCRIPT_FIXTURE.is_file():
        raise FileNotFoundError(f"找不到本地转写夹具：{TRANSCRIPT_FIXTURE}")
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "当前 Python 环境没有 Playwright；请使用已安装的 browser-smoke 依赖运行，"
            "不要在此脚本中安装或下载浏览器。"
        ) from error

    temp_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser()
    temp_root.mkdir(parents=True, exist_ok=True)
    evidence_dir = Path(
        tempfile.mkdtemp(prefix="transcript-timestamp-listening-smoke-", dir=temp_root)
    )
    screenshot_dir = evidence_dir / "screenshots"
    screenshot_dir.mkdir()
    smoke_log = evidence_dir / "smoke.log"
    temp_dir = Path(tempfile.mkdtemp(prefix="timestamp-listening-runtime-", dir=temp_root))
    data_dir = temp_dir / "meeting-data"
    meeting_id, record, copied_audio_path = seed_meeting(data_dir)
    before_hash = file_sha256(RECORDING)
    assert file_sha256(copied_audio_path) == before_hash, "复制到临时会议的音频与来源不一致"

    environment = os.environ.copy()
    environment["MTS_DATA_DIR"] = str(data_dir)
    environment["MTS_MODEL_CACHE"] = str(temp_dir / "models")
    environment["TMPDIR"] = str(temp_dir)
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    server_log = evidence_dir / "server.log"
    app = None
    browser = None
    context = None
    page = None
    playwright_runtime = None
    local_responses: list[tuple[str, int]] = []
    timestamp_checks: list[dict[str, object]] = []
    external_requests: list[str] = []
    browser_errors: list[str] = []

    try:
        playwright_runtime = sync_playwright().start()
        browser = playwright_runtime.chromium.launch(headless=True)
        context = browser.new_context()

        def route_request(route: Route) -> None:
            request_url = route.request.url
            hostname = urlsplit(request_url).hostname
            if hostname not in LOCAL_HOSTS:
                external_requests.append(request_url)
                route.abort()
                return
            route.continue_()

        context.route("**/*", route_request)
        page = context.new_page()
        page.set_default_timeout(20_000)
        page.on(
            "console",
            lambda message: browser_errors.append(f"console.error: {message.text}")
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))

        def record_response(response: object) -> None:
            url = urlsplit(response.url)
            if url.hostname in LOCAL_HOSTS:
                local_responses.append((url.path, response.status))
                if response.status >= 500:
                    browser_errors.append(f"HTTP {response.status}: {response.url}")

        page.on("response", record_response)
        app = start_app(port, environment, server_log)
        wait_for_server(app, base_url)
        page.goto(base_url, wait_until="networkidle")
        select_meeting(page, meeting_id)
        wait_for_meeting(page, len(record["segments"]))

        segments = record["segments"]
        timestamp_checks.append(verify_timestamp_click(
            page,
            segment_index=0,
            expected_start=float(segments[0]["start"]),
            expected_text=str(segments[0]["text"]),
            screenshot_path=screenshot_dir / "01-开场时间戳试听.png",
            description="开场片段",
        ))
        timestamp_checks.append(verify_timestamp_click(
            page,
            segment_index=1,
            expected_start=float(segments[1]["start"]),
            expected_text=str(segments[1]["text"]),
            screenshot_path=screenshot_dir / "02-中段时间戳试听.png",
            description="中段片段",
        ))

        speaker = str(segments[2]["speaker"])
        page.locator("#speaker-filter").select_option(f"speaker:{speaker}")
        filtered_row = page.locator('.segment[data-index="2"]')
        page.wait_for_function(
            """() => {
              const row = document.querySelector('.segment[data-index="2"]');
              return row && row.getClientRects().length > 0;
            }""",
            timeout=10_000,
        )
        assert page.locator("#speaker-filter").input_value() == f"speaker:{speaker}"
        timestamp_checks.append(verify_timestamp_click(
            page,
            segment_index=2,
            expected_start=float(segments[2]["start"]),
            expected_text=str(segments[2]["text"]),
            screenshot_path=screenshot_dir / "03-发言人筛选后时间戳试听.png",
            description="发言人筛选后的片段",
        ))
        assert filtered_row.is_visible(), "筛选后的试听片段未显示"

        successful_paths = {path for path, status in local_responses if 200 <= status < 300}
        assert "/api/audio" in successful_paths, (
            f"未观察到成功的本地录音请求：{local_responses}"
        )
        assert not external_requests, "测试期间检测到并阻止了外部网络请求：\n" + "\n".join(
            external_requests
        )
        assert not browser_errors, "浏览器检查发现错误：\n" + "\n".join(browser_errors)
        after_hash = file_sha256(RECORDING)
        copied_after_hash = file_sha256(copied_audio_path)
        assert after_hash == before_hash == copied_after_hash, "试听操作改动了源 WAV 文件"

        if app is not None and app.poll() is None:
            stop_app(app)
            app = None
        if server_log.exists():
            server_output = server_log.read_text(encoding="utf-8", errors="replace")
            assert "Traceback" not in server_output, f"网页服务日志包含异常：\n{server_output}"

        smoke_log.write_text(
            "通过：真实 Chromium 使用本地 WAV 完成开场、中段和发言人筛选后的时间戳试听。\n"
            f"会议 ID：{meeting_id}\n"
            f"本地录音响应：{[(path, status) for path, status in local_responses if path == '/api/audio']}\n"
            "外部请求：0\n"
            f"源 WAV SHA256：{before_hash}（试听前后保持不变）\n"
            f"播放器状态：{timestamp_checks}\n"
            f"截图目录：{screenshot_dir}\n",
            encoding="utf-8",
        )
        (evidence_dir / "result.json").write_text(
            json.dumps(
                {
                    "meeting_id": meeting_id,
                    "audio_responses": [
                        {"path": path, "status": status}
                        for path, status in local_responses
                        if path == "/api/audio"
                    ],
                    "timestamp_checks": timestamp_checks,
                    "external_request_count": len(external_requests),
                    "browser_error_count": len(browser_errors),
                    "source_wav_sha256": before_hash,
                    "source_wav_unchanged": after_hash == before_hash == copied_after_hash,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    except BaseException as error:
        screenshot_error = None
        if page is not None:
            try:
                page.screenshot(path=str(screenshot_dir / "失败现场.png"), full_page=True)
            except (OSError, PlaywrightError) as screenshot_exception:
                screenshot_error = (
                    f"{type(screenshot_exception).__name__}: {screenshot_exception}"
                )
        smoke_log.write_text(
            f"失败：{type(error).__name__}: {error}\n"
            f"本地响应：{local_responses}\n"
            f"被阻止的外部请求：{external_requests}\n"
            f"浏览器错误：{browser_errors}\n"
            f"失败截图错误：{screenshot_error or '无'}\n",
            encoding="utf-8",
        )
        raise
    finally:
        if app is not None and app.poll() is None:
            stop_app(app)
        if context is not None:
            context.close()
        if browser is not None:
            browser.close()
        if playwright_runtime is not None:
            playwright_runtime.stop()
        shutil.rmtree(temp_dir, ignore_errors=True)

    print(f"通过：时间戳点击定位并开始回听；截图和日志保存在 {evidence_dir}")
    return evidence_dir


if __name__ == "__main__":
    run()
