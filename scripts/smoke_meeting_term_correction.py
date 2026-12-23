"""通过真实 Chromium 验证会议结果术语更正、保存和字幕下载。

脚本只重放随附的脱敏结果，不调用 ASR。截图、实际下载的字幕、服务日志和
JSON 核验摘要会保存在 ``$TMPDIR`` 下的持久化证据目录中。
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
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures"
RESULT_FIXTURE = FIXTURE_DIR / "search-and-correction-transcript.json"
MEETING_NAME = "脱敏会议术语更正验证"
FIND_TEXT = "Orion"
REPLACEMENT_TEXT = "Aurora"
FIXTURE_SEGMENT = {
    "start": 0.0,
    "end": 4.16,
    "text": "The project is called Orion, Orion will launch in April.",
    "speaker": None,
}
ORIGINAL_SEGMENTS = [
    {
        "start": 0.0,
        "end": 2.08,
        "text": "The project is called Orion,",
        "speaker": "发言人甲",
    },
    {
        "start": 2.08,
        "end": 4.16,
        "text": "Orion will launch in April.",
        "speaker": "发言人乙",
    },
]
CORRECTED_SEGMENTS = [
    {
        **ORIGINAL_SEGMENTS[0],
        "text": "The project is called Aurora,",
    },
    ORIGINAL_SEGMENTS[1],
]
EXPECTED_SRT = (
    "1\n"
    "00:00:00,000 --> 00:00:02,080\n"
    "发言人甲：The project is called Aurora,\n"
    "\n"
    "2\n"
    "00:00:02,080 --> 00:00:04,160\n"
    "发言人乙：Orion will launch in April.\n"
)
EXPECTED_VTT = (
    "WEBVTT\n"
    "\n"
    "00:00:00.000 --> 00:00:02.080\n"
    "发言人甲：The project is called Aurora,\n"
    "\n"
    "00:00:02.080 --> 00:00:04.160\n"
    "发言人乙：Orion will launch in April.\n"
)
SEGMENT_FIELDS = ("start", "end", "speaker", "text")


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(
    port: int, environment: dict[str, str], log_path: Path
) -> subprocess.Popen[bytes]:
    command = [
        sys.executable,
        "-B",
        "-c",
        f"from meeting_transcript_studio.web import serve; serve(host='127.0.0.1', port={port})",
    ]
    log_file = log_path.open("ab")
    try:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=environment,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    except Exception:
        log_file.close()
        raise
    process._smoke_log_file = log_file  # type: ignore[attr-defined]
    return process


def stop_app(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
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


def get_record(base_url: str) -> dict[str, Any]:
    with urllib.request.urlopen(f"{base_url}/api/transcript", timeout=10) as response:
        return json.loads(response.read())


def segment_core(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: segment.get(key) for key in SEGMENT_FIELDS} for segment in segments]


def prepare_saved_meeting(data_dir: Path) -> None:
    fixture = json.loads(RESULT_FIXTURE.read_text(encoding="utf-8"))
    if fixture["segments"] != [FIXTURE_SEGMENT]:
        raise AssertionError("脱敏会议结果夹具与本冒烟预期不一致。")
    recording = FIXTURE_DIR / fixture["recording"]
    audio_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(recording, data_dir / audio_name)
    record = {
        "segments": ORIGINAL_SEGMENTS,
        "chapter_markers": [],
        "speakers": ["发言人甲", "发言人乙"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": fixture["audio_duration"],
        "meeting_name": MEETING_NAME,
        "meeting_date": "2026-12-18",
        "minutes_summary": "",
        "topic_chapters": None,
        "topic_chapters_generated": False,
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def save_screenshot(page: Page, evidence_dir: Path, name: str) -> str:
    page.screenshot(path=str(evidence_dir / name), full_page=True)
    return name


def verify_record(
    base_url: str, expected_segments: list[dict[str, Any]]
) -> dict[str, Any]:
    record = get_record(base_url)
    assert segment_core(record["segments"]) == segment_core(
        expected_segments
    ), "保存结果中的正文、时间戳或说话人信息不符。"
    return record


def verify_cancel(page: Page, base_url: str, evidence_dir: Path) -> None:
    page.locator("#replace-find").fill(FIND_TEXT)
    page.locator("#replace-with").fill(REPLACEMENT_TEXT)
    page.locator("#preview-replacement").click()
    page.wait_for_function(
        "document.querySelectorAll('#correction-preview .replacement-row').length === 2"
    )
    groups = page.locator("#correction-preview .replacement-segment")
    assert groups.count() == 2
    assert "第 1 段" in groups.nth(0).inner_text()
    assert "发言人：发言人甲" in groups.nth(0).inner_text()
    assert "第 2 段" in groups.nth(1).inner_text()
    assert "发言人：发言人乙" in groups.nth(1).inner_text()
    rows = page.locator("#correction-preview .replacement-row")
    expected_preview = [
        (
            "原文：The project is called Orion,",
            "修订：The project is called Aurora,",
        ),
        (
            "原文：Orion will launch in April.",
            "修订：Aurora will launch in April.",
        ),
    ]
    for index, expected in enumerate(expected_preview):
        text = rows.nth(index).inner_text()
        assert all(line in text for line in expected), f"第 {index + 1} 处预览前后文不符。"
    assert "找到 2 处匹配，分布在 2 段" in page.locator(
        "#replacement-status"
    ).inner_text()
    save_screenshot(page, evidence_dir, "01-preview-two-matches.png")

    page.locator("#cancel-replacement-preview").click()
    page.wait_for_function(
        "document.querySelectorAll('#correction-preview .replacement-row').length === 0"
    )
    assert "已取消预览，未应用任何更正" in page.locator(
        "#replacement-status"
    ).inner_text()
    assert page.locator("#apply-corrections").is_hidden()
    assert segment_core(get_record(base_url)["segments"]) == segment_core(
        ORIGINAL_SEGMENTS
    ), "取消预览不应修改保存结果。"
    save_screenshot(page, evidence_dir, "02-cancelled-unchanged.png")


def verify_no_match(page: Page, base_url: str, evidence_dir: Path, requests: list[str]) -> None:
    page.locator("#replace-find").fill("UnlistedTerm")
    page.locator("#replace-with").fill(REPLACEMENT_TEXT)
    write_requests_before = [
        request
        for request in requests
        if request in {"POST /api/transcript/save", "POST /api/replace/apply"}
    ]
    page.locator("#preview-replacement").click()
    page.wait_for_function(
        "document.querySelector('#replacement-status').textContent.includes('未找到匹配项')"
    )
    assert "0 处、0 段" in page.locator("#replacement-status").inner_text()
    assert page.locator("#correction-preview .replacement-row").count() == 0
    assert page.locator("#apply-corrections").is_hidden()
    assert segment_core(get_record(base_url)["segments"]) == segment_core(
        ORIGINAL_SEGMENTS
    ), "无命中预览不应修改保存结果。"
    write_requests_after = [
        request
        for request in requests
        if request in {"POST /api/transcript/save", "POST /api/replace/apply"}
    ]
    assert write_requests_after == write_requests_before, "无命中预览不应调用写入接口。"
    save_screenshot(page, evidence_dir, "00-no-match-unchanged.png")


def apply_selected_correction(
    page: Page, base_url: str, evidence_dir: Path, requests: list[str]
) -> None:
    page.locator("#preview-replacement").click()
    page.wait_for_function(
        "document.querySelectorAll('#correction-preview .replacement-row').length === 2"
    )
    rows = page.locator("#correction-preview .replacement-row")
    first_checkbox = rows.nth(0).locator("input[data-match-id]")
    second_checkbox = rows.nth(1).locator("input[data-match-id]")
    assert first_checkbox.is_checked() and second_checkbox.is_checked()
    second_checkbox.uncheck()
    assert first_checkbox.is_checked() and not second_checkbox.is_checked()
    save_screenshot(page, evidence_dir, "03-selected-first-match.png")

    page.locator("#apply-corrections").click()
    page.wait_for_function(
        "document.querySelector('#replacement-status').textContent.includes('已修正 1 处')"
    )
    assert page.locator("#replacement-status").inner_text() == "已修正 1 处。"
    assert "POST /api/replace/apply" in requests, "页面没有走正式更正保存接口。"
    saved_record = verify_record(base_url, CORRECTED_SEGMENTS)
    assert saved_record["can_undo"] is True
    save_screenshot(page, evidence_dir, "04-correction-saved.png")

    page.reload(wait_until="networkidle")
    page.wait_for_function(
        """expected => {
          const segments = [...document.querySelectorAll('#segment-list .segment')];
          return segments.length === expected.length
            && segments.map((segment) => segment.querySelector('.segment-text')?.textContent)
              .every((text, index) => text === expected[index]);
        }""",
        arg=[segment["text"] for segment in CORRECTED_SEGMENTS],
    )
    refreshed_record = verify_record(base_url, CORRECTED_SEGMENTS)
    assert refreshed_record["can_undo"] is True
    save_screenshot(page, evidence_dir, "05-refresh-persistence.png")


def export_subtitle(
    page: Page,
    evidence_dir: Path,
    requests: list[str],
    format_name: str,
    expected: str,
) -> str:
    page.locator("#export-format").select_option(format_name)
    with page.expect_download(timeout=30_000) as download_event:
        page.locator(".export-button").click()
    subtitle_path = evidence_dir / f"corrected-meeting.{format_name}"
    download_event.value.save_as(subtitle_path)
    subtitle = subtitle_path.read_text(encoding="utf-8")
    assert subtitle == expected, f"实际下载 {format_name.upper()} 字幕与预期不符：\n{subtitle}"
    assert "POST /api/export" in requests, "页面没有走正式字幕导出接口。"
    save_screenshot(page, evidence_dir, f"06-subtitle-{format_name}-export.png")
    return subtitle


def run() -> Path:
    tmpdir_value = os.environ.get("TMPDIR")
    if not tmpdir_value:
        raise RuntimeError("请先将 TMPDIR 设置为临时工作目录。")
    tmpdir = Path(tmpdir_value).resolve()
    tmpdir.mkdir(parents=True, exist_ok=True)
    if not RESULT_FIXTURE.is_file():
        raise FileNotFoundError(f"找不到脱敏会议结果夹具：{RESULT_FIXTURE}")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright；请使用已安装的 browser-smoke 环境，本脚本不会安装依赖。"
        ) from error

    evidence_dir = Path(
        tempfile.mkdtemp(prefix="meeting-term-correction-smoke-", dir=tmpdir)
    )
    print(f"截图、下载字幕和日志目录：{evidence_dir}", flush=True)
    browser_errors: list[str] = []
    requests: list[str] = []
    with tempfile.TemporaryDirectory(
        prefix="meeting-term-correction-data-", dir=tmpdir
    ) as temporary:
        data_dir = Path(temporary) / "meeting-data"
        data_dir.mkdir()
        prepare_saved_meeting(data_dir)
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["PYTHONUNBUFFERED"] = "1"
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = evidence_dir / "server.log"
        app: subprocess.Popen[bytes] | None = None

        with sync_playwright() as playwright:
            executable = Path(playwright.chromium.executable_path)
            if not executable.is_file():
                raise RuntimeError(
                    f"找不到已安装的 Chromium：{executable}；"
                    "请设置 PLAYWRIGHT_BROWSERS_PATH，本脚本不会下载浏览器。"
                )
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                accept_downloads=True, viewport={"width": 1440, "height": 1000}
            )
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
            page.on(
                "request",
                lambda request: requests.append(
                    f"{request.method} {request.url.split('?', 1)[0].removeprefix(base_url)}"
                )
                if request.url.startswith(base_url)
                else None,
            )
            try:
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_function(
                    "document.querySelectorAll('#segment-list .segment').length === 2"
                )
                assert page.locator("#file-name").inner_text() == MEETING_NAME
                assert segment_core(get_record(base_url)["segments"]) == segment_core(
                    ORIGINAL_SEGMENTS
                )

                verify_no_match(page, base_url, evidence_dir, requests)
                verify_cancel(page, base_url, evidence_dir)
                apply_selected_correction(page, base_url, evidence_dir, requests)
                srt = export_subtitle(
                    page, evidence_dir, requests, "srt", EXPECTED_SRT
                )
                vtt = export_subtitle(
                    page, evidence_dir, requests, "vtt", EXPECTED_VTT
                )
                assert not browser_errors, "浏览器或服务端错误：\n" + "\n".join(
                    browser_errors
                )

                result = {
                    "scenario": "脱敏会议结果：预览、取消、选择一处、保存、刷新和字幕下载",
                    "fixture": RESULT_FIXTURE.name,
                    "asr_invoked": False,
                    "asr_accuracy_measured": False,
                    "original_segments": segment_core(ORIGINAL_SEGMENTS),
                    "corrected_segments": segment_core(CORRECTED_SEGMENTS),
                    "preview_match_count": 2,
                    "selected_match_count": 1,
                    "no_match_without_changes": True,
                    "cancelled_without_changes": True,
                    "refresh_persistence_verified": True,
                    "timestamp_and_speaker_preserved": True,
                    "downloads": {
                        "srt": {
                            "path": "corrected-meeting.srt",
                            "format": "srt",
                            "content": srt,
                        },
                        "vtt": {
                            "path": "corrected-meeting.vtt",
                            "format": "vtt",
                            "content": vtt,
                        },
                    },
                    "requests": requests,
                    "browser_errors": browser_errors,
                    "screenshots": sorted(path.name for path in evidence_dir.glob("*.png")),
                }
                (evidence_dir / "result.json").write_text(
                    json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            finally:
                if app is not None:
                    stop_app(app)
                context.close()
                browser.close()
                log_destination = evidence_dir / "server.log"
                if log_path.is_file() and log_path.resolve() != log_destination.resolve():
                    shutil.copyfile(log_path, log_destination)

    print(
        "通过：脱敏会议结果仅修正选中的一处，取消操作无更改；"
        f"刷新和下载字幕已核验，ASR 准确率未测量。证据：{evidence_dir}"
    )
    return evidence_dir


if __name__ == "__main__":
    run()
