"""通过真实浏览器验证单段转写校对、搜索回听及字幕导出。

脚本将随附演示录音与转写样例放入隔离的临时数据目录，不调用语音识别。
运行前安装浏览器冒烟依赖，并准备 Playwright Chromium：
    uv sync --extra browser-smoke
    uv run playwright install chromium
    uv run python scripts/smoke_transcript_correction.py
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
RECORDING = ROOT / "tests" / "fixtures" / "search-and-correction.wav"
TRANSCRIPT_FIXTURE = ROOT / "tests" / "fixtures" / "search-and-correction-transcript.json"
TRANSCRIPT_RECORD = json.loads(TRANSCRIPT_FIXTURE.read_text(encoding="utf-8"))
FIXTURE_SEGMENT = TRANSCRIPT_RECORD["segments"][0]
ORIGINAL_SEGMENTS = [
    {
        **FIXTURE_SEGMENT,
        "start": 0.0,
        "end": 2.08,
        "text": "The project is called Orion,",
    },
    {
        **FIXTURE_SEGMENT,
        "start": 2.08,
        "end": 4.16,
        "text": "Orion will launch in April.",
    },
]
CORRECTED_TEXT = "The project is called Aurora,"
UNCHANGED_TEXT = "Orion will launch in April."
CORRECTED_SEGMENTS = [
    {
        **ORIGINAL_SEGMENTS[0],
        "speaker": ORIGINAL_SEGMENTS[0].get("speaker") or "",
        "text": CORRECTED_TEXT,
    },
    {**ORIGINAL_SEGMENTS[1], "speaker": ORIGINAL_SEGMENTS[1].get("speaker") or ""},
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
        "speakers": [],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": media_name,
        "audio_duration": TRANSCRIPT_RECORD["audio_duration"],
        "meeting_name": "单段校对演示录音.wav",
        "meeting_date": "2026-12-11",
        "minutes_summary": "",
        "topic_chapters": None,
        "topic_chapters_generated": False,
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def transcript_record(base_url: str) -> dict[str, object]:
    with urllib.request.urlopen(f"{base_url}/api/transcript", timeout=10) as response:
        return json.loads(response.read())


def wait_for_saved_transcript(base_url: str) -> dict[str, object]:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        record = transcript_record(base_url)
        segments = record.get("segments", [])
        if segments and segments[0].get("text") == CORRECTED_TEXT:
            return record
        time.sleep(0.1)
    raise AssertionError("编辑后的文本没有写入转写记录。")


def verify_editor_correction(page: Page, base_url: str) -> None:
    page.wait_for_function("document.querySelectorAll('#segment-list .segment').length === 2")
    assert page.locator("#file-name").inner_text() == "单段校对演示录音.wav"

    row = page.locator('#segment-list .segment[data-index="0"]')
    row.locator('[data-action="edit"]').click()
    editor = page.locator('textarea[aria-label="校对第 1 段文字"]')
    editor.fill(CORRECTED_TEXT)
    row.locator('[data-action="edit"]').click()

    saved_record = wait_for_saved_transcript(base_url)
    saved_segments = saved_record["segments"]
    saved_core = [
        {key: segment[key] for key in ("start", "end", "speaker", "text")}
        for segment in saved_segments
    ]
    expected_core = [
        {key: segment[key] for key in ("start", "end", "speaker", "text")}
        for segment in CORRECTED_SEGMENTS
    ]
    assert saved_core == expected_core, "保存后的文本、时间戳或说话人信息不符。"

    page.reload(wait_until="networkidle")
    page.wait_for_function(
        """() => document.querySelectorAll('#segment-list .segment').length === 2
          && document.querySelector('#segment-list .segment[data-index="0"] .segment-text')
            ?.textContent.includes('The project is called Aurora,')"""
    )


def verify_search_and_playback(page: Page) -> None:
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1 && document.querySelector('#audio-player').duration > 0",
        timeout=30_000,
    )
    player = page.locator("#audio-player")
    offset = player.evaluate(
        """audio => {
          audio.pause();
          window.__smokeSeekEvents = [];
          if (!window.__smokeSeekListenerInstalled) {
            audio.addEventListener('seeked', () => {
              window.__smokeSeekEvents.push(audio.currentTime);
            });
            window.__smokeSeekListenerInstalled = true;
          }
          audio.currentTime = audio.duration / 2;
          return audio.currentTime;
        }"""
    )
    page.wait_for_function(
        "offset => window.__smokeSeekEvents.length >= 1"
        " && Math.abs(document.querySelector('#audio-player').currentTime - offset) < 0.05",
        arg=offset,
    )
    page.evaluate("document.querySelector('#audio-player').pause(); window.__smokeSeekEvents = []")

    page.locator("#search-input").fill("is called Aurora")
    page.wait_for_function(
        "document.querySelector('#search-count').textContent.trim() === '1 处'",
        timeout=15_000,
    )
    result = page.locator('#search-results button[data-result-index="0"]')
    assert result.count() == 1, "搜索修正词应命中单个片段。"
    result.click()
    page.wait_for_function("window.__smokeSeekEvents.length >= 1", timeout=10_000)
    seeked_time = float(page.evaluate("window.__smokeSeekEvents[0]"))
    assert abs(seeked_time) < 0.05, f"搜索命中后播放器定位错误：{seeked_time} 秒。"
    page.wait_for_function(
        """() => !document.querySelector('#playback-location').hidden
          && document.querySelector('#playback-location-text').textContent
            === 'The project is called Aurora,'""",
        timeout=10_000,
    )


def parse_subtitle_cues(exported: str, format_name: str) -> list[tuple[str, str, str]]:
    if format_name == "vtt":
        assert exported.startswith("WEBVTT\n\n"), "VTT 文件缺少标准头部。"
        body = exported.removeprefix("WEBVTT\n\n").strip()
    else:
        body = exported.strip()

    cues: list[tuple[str, str, str]] = []
    for block in body.split("\n\n"):
        lines = block.splitlines()
        if format_name == "srt":
            assert lines[0] == str(len(cues) + 1), "SRT 序号不连续。"
            lines = lines[1:]
        assert len(lines) >= 2, f"{format_name.upper()} 字幕块格式无效：{block}"
        start_time, separator, end_time = lines[0].partition(" --> ")
        assert separator, f"{format_name.upper()} 字幕块缺少时间范围：{block}"
        cues.append((start_time, end_time, "\n".join(lines[1:])))
    return cues


def verify_export(page: Page, downloads_dir: Path, format_name: str) -> None:
    page.locator("#export-format").select_option(format_name)
    with page.expect_download(timeout=30_000) as download_event:
        page.locator(".export-button").click()
    export_path = downloads_dir / f"transcript.{format_name}"
    download_event.value.save_as(export_path)
    exported = export_path.read_text(encoding="utf-8")

    cues = parse_subtitle_cues(exported, format_name)
    separator = "," if format_name == "srt" else "."
    expected_cues = [
        (f"00:00:00{separator}000", f"00:00:02{separator}080", CORRECTED_TEXT),
        (f"00:00:02{separator}080", f"00:00:04{separator}160", UNCHANGED_TEXT),
    ]
    assert len(cues) == len(expected_cues), f"{format_name.upper()} 片段数量有误：{len(cues)}"
    assert cues == expected_cues, (
        f"{format_name.upper()} 的文本、时间范围或未编辑片段有误：{cues}"
    )


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到随附冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 后重试。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-transcript-correction-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        downloads_dir = temp_dir / "downloads"
        data_dir.mkdir()
        downloads_dir.mkdir()
        prepare_saved_meeting(data_dir)
        evidence_dir = Path(tempfile.mkdtemp(prefix="meeting-transcript-correction-evidence-"))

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
                verify_editor_correction(page, base_url)
                verify_search_and_playback(page)
                page.screenshot(
                    path=str(evidence_dir / "transcript-correction.png"),
                    full_page=True,
                )
                verify_export(page, downloads_dir, "srt")
                verify_export(page, downloads_dir, "vtt")

                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.reload(wait_until="networkidle")
                page.wait_for_function(
                    """() => document.querySelectorAll('#segment-list .segment').length === 2
                      && document.querySelector('#segment-list .segment[data-index="0"] .segment-text')
                        ?.textContent.includes('The project is called Aurora,')"""
                )
                recovered = transcript_record(base_url)["segments"]
                recovered_core = [
                    {key: segment[key] for key in ("start", "end", "speaker", "text")}
                    for segment in recovered
                ]
                expected_core = [
                    {key: segment[key] for key in ("start", "end", "speaker", "text")}
                    for segment in CORRECTED_SEGMENTS
                ]
                assert recovered_core == expected_core, "重启后校对文本或其他片段未正确恢复。"
                assert not browser_errors, "浏览器或服务端错误：\n" + "\n".join(browser_errors)
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()

    print("单段转写校对浏览器冒烟验证通过：保存恢复、修正词搜索回听及 SRT/VTT 导出已核对。")
    print(f"脱敏截图：{evidence_dir / 'transcript-correction.png'}")


if __name__ == "__main__":
    run()
