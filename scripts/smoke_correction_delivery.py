"""通过真实 Chromium 验证纠词保存、跨会议搜索和字幕交付。

脚本仅使用随附转写与录音样例，在隔离的临时数据目录运行网页服务，不调用语音识别。
运行前安装浏览器冒烟依赖，并将 PLAYWRIGHT_BROWSERS_PATH 指向已有 Chromium：
    uv sync --extra browser-smoke
    uv run python scripts/smoke_correction_delivery.py --launch
"""

from __future__ import annotations

import argparse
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
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures"
ORION_MEETING_ID = "1" * 32
JFK_MEETING_ID = "0" * 32
MEETINGS = (
    {
        "id": JFK_MEETING_ID,
        "name": "肯尼迪就职演说片段",
        "date": "1961-01-20",
        "transcript": "short-transcript.json",
    },
    {
        "id": ORION_MEETING_ID,
        "name": "Orion 产品演示会",
        "date": "2026-04-10",
        "transcript": "search-and-correction-transcript.json",
    },
)
ORIGINAL_TEXT = "The project is called Orion, Orion will launch in April."
CORRECTED_TEXT = "The project is called Orion, Aurora will launch in April."
EXPECTED_SRT = (
    "1\n"
    "00:00:00,000 --> 00:00:04,160\n"
    f"{CORRECTED_TEXT}\n"
)
EXPECTED_VTT = (
    "WEBVTT\n\n"
    "00:00:00.000 --> 00:00:04.160\n"
    f"{CORRECTED_TEXT}\n"
)
EXPECTED_JFK_SRT = (
    "1\n"
    "00:00:00,000 --> 00:00:02,000\n"
    "John F. Kennedy：And so, my fellow Americans,\n\n"
    "2\n"
    "00:00:03,000 --> 00:00:05,000\n"
    "John F. Kennedy：ask not what your country can do for you\n\n"
    "3\n"
    "00:00:09,000 --> 00:00:11,000\n"
    "John F. Kennedy：ask what you can do for your country.\n"
)
EXPECTED_JFK_VTT = (
    "WEBVTT\n\n"
    "00:00:00.000 --> 00:00:02.000\n"
    "John F. Kennedy：And so, my fellow Americans,\n\n"
    "00:00:03.000 --> 00:00:05.000\n"
    "John F. Kennedy：ask not what your country can do for you\n\n"
    "00:00:09.000 --> 00:00:11.000\n"
    "John F. Kennedy：ask what you can do for your country.\n"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="验证纠词交付的真实浏览器流程。")
    parser.add_argument(
        "--launch",
        action="store_true",
        help="启动隔离的本地网页服务和 Chromium，并执行交付冒烟。",
    )
    args = parser.parse_args()
    if not args.launch:
        parser.error("请使用 --launch 启动隔离网页服务并执行冒烟验证。")
    return args


def prepare_fixture_meetings(data_dir: Path) -> None:
    for fixture in MEETINGS:
        meeting_dir = data_dir / "meetings" / str(fixture["id"])
        meeting_dir.mkdir(parents=True)
        transcript = json.loads(
            (FIXTURE_DIR / str(fixture["transcript"])).read_text(encoding="utf-8")
        )
        recording = FIXTURE_DIR / str(transcript["recording"])
        audio_name = f"audio-{fixture['id']}{recording.suffix.lower()}"
        shutil.copyfile(recording, meeting_dir / audio_name)
        segments = transcript["segments"]
        speakers = list(
            dict.fromkeys(
                str(segment["speaker"])
                for segment in segments
                if segment.get("speaker")
            )
        )
        record = {
            "segments": segments,
            "chapter_markers": [],
            "speakers": speakers,
            "speaker_colors": {},
            "undo_segments": None,
            "undo_patches": None,
            "audio_source": audio_name,
            "audio_duration": transcript["audio_duration"],
            "meeting_name": fixture["name"],
            "meeting_date": fixture["date"],
            "minutes_summary": "",
            "topic_chapters": None,
            "topic_chapters_generated": False,
        }
        (meeting_dir / "transcript.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(
    port: int, environment: dict[str, str], log_path: Path
) -> subprocess.Popen[bytes]:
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


def wait_for_server(process: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("网页服务意外退出，请检查服务日志。")
        try:
            with urllib.request.urlopen(base_url, timeout=1):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时。")


def apply_correction(page: Page) -> None:
    page.wait_for_function("document.querySelectorAll('#segment-list .segment').length === 1")
    page.locator("#replace-find").fill("Orion")
    page.locator("#replace-with").fill("Aurora")
    page.locator("#preview-replacement").click()
    page.wait_for_function(
        "document.querySelectorAll('#correction-preview .replacement-row').length === 2"
    )

    rows = page.locator("#correction-preview .replacement-row")
    assert rows.nth(0).locator("input[data-match-id]").is_checked()
    assert rows.nth(1).locator("input[data-match-id]").is_checked()
    assert ORIGINAL_TEXT in rows.nth(0).inner_text()
    rows.nth(0).locator("input[data-match-id]").uncheck()
    rows.nth(1).locator("input[data-match-id]").check()
    page.locator("#apply-corrections").click()
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('已修正 1 处')"
    )
    page.wait_for_function(
        f"""async () => {{
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === '{ORION_MEETING_ID}'
            && record.segments?.[0]?.text === '{CORRECTED_TEXT}'
            && record.can_undo === true;
        }}"""
    )


def verify_reopened_correction(page: Page) -> None:
    page.reload(wait_until="networkidle")
    page.wait_for_function(
        f"""() => document.querySelectorAll('#segment-list .segment').length === 1
          && document.querySelector('#segment-list .segment[data-index="0"] .segment-text')
            ?.textContent.includes('{CORRECTED_TEXT}')"""
    )
    assert page.locator("#undo-correction").is_enabled(), "重开后应保留本次修正的撤销状态。"
    record = page.evaluate(
        """async () => {
          const response = await fetch('/api/transcript');
          return response.json();
        }"""
    )
    assert record["meeting_id"] == ORION_MEETING_ID
    assert record["can_undo"] is True
    saved_core = [
        {key: segment.get(key) for key in ("start", "end", "text", "speaker")}
        for segment in record["segments"]
    ]
    assert saved_core == [
        {
            "start": 0.0,
            "end": 4.16,
            "text": CORRECTED_TEXT,
            "speaker": "",
        }
    ], "重新打开后的文本、时间码或说话人信息不符。"


def set_search_query(page: Page, query: str) -> None:
    page.locator("#meeting-search-meeting").select_option(value="")
    page.wait_for_function(
        "document.querySelector('#meeting-search-meeting').value === ''"
    )
    page.locator("#meeting-search-query").fill(query)


def wait_for_single_search_result(page: Page, meeting_id: str, start: float) -> None:
    page.wait_for_function(
        """({ meetingId, start }) => {
          const results = document.querySelectorAll('#meeting-search-results [data-search-result]');
          if (results.length !== 1) return false;
          const result = results[0];
          return result.dataset.meetingId === meetingId
            && Math.abs(Number(result.dataset.start) - start) < 0.01;
        }""",
        arg={"meetingId": meeting_id, "start": start},
    )


def verify_cross_meeting_search(page: Page) -> None:
    set_search_query(page, "ask not what your country")
    wait_for_single_search_result(page, JFK_MEETING_ID, 3.0)
    jfk_result = page.locator("#meeting-search-results [data-search-result]").first
    assert "肯尼迪就职演说片段" in jfk_result.inner_text()
    assert "ask not what your country can do for you" in jfk_result.inner_text()
    jfk_result.click()
    page.wait_for_function(
        "document.querySelector('#meeting-search-status').textContent.includes('已定位到')"
    )
    page.wait_for_function(
        f"""async () => {{
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === '{JFK_MEETING_ID}'
            && record.segments?.[1]?.text === 'ask not what your country can do for you';
        }}"""
    )
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return player.readyState >= 1 && player.currentTime >= 3 && player.currentTime < 5;
        }"""
    )

    set_search_query(page, "Aurora")
    wait_for_single_search_result(page, ORION_MEETING_ID, 0.0)
    result = page.locator("#meeting-search-results [data-search-result]").first
    result_text = result.inner_text()
    assert "Orion 产品演示会" in result_text
    assert CORRECTED_TEXT in result_text, "跨会议搜索上下文未使用修正后的片段文字。"
    assert result.locator("mark.search-match").inner_text() == "Aurora"
    result.click()
    page.wait_for_function(
        f"""async () => {{
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === '{ORION_MEETING_ID}'
            && record.segments?.[0]?.text === '{CORRECTED_TEXT}';
        }}"""
    )
    page.wait_for_function(
        f"""() => document.querySelector(
          '#segment-list .segment[data-index="0"] .segment-text'
        )?.textContent === '{CORRECTED_TEXT}'"""
    )
    assert page.locator('#segment-list .segment[data-index="0"] .segment-text').inner_text() == (
        CORRECTED_TEXT
    ), "搜索结果没有打开正确的会议片段。"


def download_and_verify_subtitles(
    page: Page,
    downloads_dir: Path,
    filename_prefix: str,
    expected_by_format: dict[str, str],
) -> None:
    for format_name, expected in expected_by_format.items():
        page.locator("#export-format").select_option(format_name)
        with page.expect_download(timeout=30_000) as download_event:
            page.locator(".export-button").click()
        download = download_event.value
        assert download.suggested_filename == f"会议记录.{format_name}"
        download_path = downloads_dir / f"{filename_prefix}.{format_name}"
        download.save_as(download_path)
        content = download_path.read_text(encoding="utf-8")
        assert content == expected, (
            f"{format_name.upper()} 内容、时间码、片段数或纠词命中状态不符：\n{content}"
        )
        if format_name == "vtt":
            assert content.startswith("WEBVTT\n\n"), "VTT 文件缺少标准头部。"
        expected_cue_count = expected.count(" --> ")
        assert content.count(" --> ") == expected_cue_count, (
            f"{format_name.upper()} 片段数量有误：预期 {expected_cue_count} 段。"
        )


def verify_subtitle_downloads(page: Page, downloads_dir: Path) -> None:
    download_and_verify_subtitles(
        page,
        downloads_dir,
        "orion-corrected",
        {"srt": EXPECTED_SRT, "vtt": EXPECTED_VTT},
    )

    set_search_query(page, "ask not what your country")
    wait_for_single_search_result(page, JFK_MEETING_ID, 3.0)
    page.locator("#meeting-search-results [data-search-result]").first.click()
    page.wait_for_function(
        f"""async () => {{
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === '{JFK_MEETING_ID}'
            && record.segments?.length === 3
            && record.segments.every(segment => segment.speaker === 'John F. Kennedy');
        }}"""
    )
    download_and_verify_subtitles(
        page,
        downloads_dir,
        "jfk-speaker-labeled",
        {"srt": EXPECTED_JFK_SRT, "vtt": EXPECTED_JFK_VTT},
    )


def run() -> None:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 后重试。"
        ) from error

    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir())
    temporary_root.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(
        tempfile.mkdtemp(prefix="correction-delivery-smoke-", dir=temporary_root)
    )
    try:
        data_dir = temp_dir / "meeting-data"
        downloads_dir = temp_dir / "downloads"
        runtime_tmp = temp_dir / "runtime-tmp"
        data_dir.mkdir()
        downloads_dir.mkdir()
        runtime_tmp.mkdir()
        prepare_fixture_meetings(data_dir)

        environment = os.environ.copy()
        environment["TMPDIR"] = str(runtime_tmp)
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"

        page: Page | None = None
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except Exception as error:
                raise RuntimeError(
                    "无法启动 Playwright Chromium。脚本不会自动安装浏览器；"
                    "请先运行 `uv run playwright install chromium`。"
                    f"启动错误：{error}"
                ) from error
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
                lambda response: browser_errors.append(f"HTTP {response.status}: {response.url}")
                if response.status >= 500
                else None,
            )
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                context.add_cookies(
                    [{"name": "MTS_MEETING_ID", "value": ORION_MEETING_ID, "url": base_url}]
                )
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_function(
                    "document.querySelectorAll('#segment-list .segment').length === 1"
                )
                apply_correction(page)

                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                verify_reopened_correction(page)
                page.screenshot(path=temp_dir / "orion-correction-reopened.png", full_page=True)
                verify_cross_meeting_search(page)
                verify_subtitle_downloads(page, downloads_dir)
                page.screenshot(path=temp_dir / "jfk-subtitles-verified.png", full_page=True)
                assert not browser_errors, "浏览器或服务端错误：\n" + "\n".join(browser_errors)
            except Exception:
                if page is not None and not page.is_closed():
                    try:
                        page.screenshot(path=temp_dir / "failure.png", full_page=True)
                    except (OSError, PlaywrightError) as screenshot_error:
                        print(f"无法保存失败截图：{screenshot_error}", file=sys.stderr)
                raise
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
    except Exception:
        print(f"冒烟证据保留在：{temp_dir}", file=sys.stderr)
        raise
    print("纠词交付浏览器冒烟验证通过：保存重开、跨会议搜索和 SRT/WebVTT 下载均已核对。")
    print(f"冒烟证据保留在：{temp_dir}")


if __name__ == "__main__":
    parse_args()
    run()
