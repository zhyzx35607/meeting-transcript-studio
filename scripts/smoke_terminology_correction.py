"""通过真实浏览器验证转录稿术语更正、持久性和字幕导出。

脚本使用独立临时会议记录和随附的脱敏 WAV，不调用语音识别；运行结果
（截图、服务日志、字幕文件和 JSON 核验摘要）保存在证据目录中。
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
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "search-and-correction.wav"
MEETING_NAME = "合成术语纠错示例"
ORIGINAL_SEGMENTS = [
    {
        "id": "synthetic-segment-1",
        "start": 0.0,
        "end": 1.8,
        "speaker": "合成发言人甲",
        "text": "Orion 项目由合成团队甲介绍，Orion 计划下周上线。",
    },
    {
        "id": "synthetic-segment-2",
        "start": 1.8,
        "end": 4.16,
        "speaker": "合成发言人乙",
        "text": "合成发言人乙确认，Orion 客户试点将按期启动。",
    },
]
CORRECTED_SEGMENTS = [
    {
        **ORIGINAL_SEGMENTS[0],
        "text": "天枢 项目由合成团队甲介绍，Orion 计划下周上线。",
    },
    {
        **ORIGINAL_SEGMENTS[1],
        "text": "合成发言人乙确认，天枢 客户试点将按期启动。",
    },
]
CHAPTER_MARKER = {"id": "synthetic-chapter-launch", "title": "上线计划", "time": 1.8}
SEGMENT_FIELDS = ("id", "start", "end", "speaker", "text")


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


def get_json(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.loads(response.read())


def segment_core(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: segment.get(key) for key in SEGMENT_FIELDS} for segment in segments]


def prepare_saved_meeting(data_dir: Path) -> None:
    media_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(RECORDING, data_dir / media_name)
    record = {
        "segments": ORIGINAL_SEGMENTS,
        "chapter_markers": [CHAPTER_MARKER],
        "speakers": ["合成发言人甲", "合成发言人乙"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": media_name,
        "audio_duration": 4.16,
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


def save_screenshot(page: Page, directory: Path, name: str, *, full_page: bool = False) -> str:
    path = directory / name
    page.screenshot(path=str(path), full_page=full_page)
    return str(path.name)


def load_and_verify_page(page: Page, expected_segments: list[dict[str, Any]]) -> None:
    page.wait_for_function(
        """() => document.querySelectorAll('#segment-list .segment').length === 2
          && document.querySelectorAll('#chapter-list .chapter-item[data-marker-id]').length === 1"""
    )
    rows = page.locator("#segment-list .segment")
    for index, segment in enumerate(expected_segments):
        row = rows.nth(index)
        assert row.locator(".segment-text").inner_text() == segment["text"]
        assert row.locator(".segment-time").inner_text() == (
            "00:00" if index == 0 else "00:01"
        )
        assert row.get_attribute("data-speaker") == segment["speaker"]
    marker = page.locator("#chapter-list .chapter-item[data-marker-id]")
    assert marker.get_attribute("data-marker-id") == CHAPTER_MARKER["id"]
    assert marker.locator("input[data-chapter-field='title']").input_value() == CHAPTER_MARKER[
        "title"
    ]
    assert marker.locator("input[data-chapter-field='time']").input_value() == "1.8"


def verify_api_record(
    base_url: str, expected_segments: list[dict[str, Any]]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    record = get_json(f"{base_url}/api/transcript")
    markers = get_json(f"{base_url}/api/chapter-markers")["markers"]
    assert segment_core(record["segments"]) == segment_core(expected_segments), (
        "保存记录中的段落 ID、时间戳、发言人或正文不符。"
    )
    assert markers == [CHAPTER_MARKER], "章节标识、标题或时间发生变化。"
    marker_segment = next(
        segment
        for segment in record["segments"]
        if segment["start"] <= CHAPTER_MARKER["time"] < segment["end"]
    )
    assert marker_segment["id"] == "synthetic-segment-2", "章节书签不再关联原段落。"
    return record, markers


def verify_preview_rows(page: Page, screenshot_dir: Path) -> list[str]:
    page.locator("#replace-find").fill("Orion")
    page.locator("#replace-with").fill("天枢")
    page.locator("#preview-replacement").click()
    page.wait_for_function(
        "document.querySelectorAll('#correction-preview .replacement-row').length === 3"
    )

    rows = page.locator("#correction-preview .replacement-row")
    expected_before = [
        ORIGINAL_SEGMENTS[0]["text"],
        ORIGINAL_SEGMENTS[0]["text"],
        ORIGINAL_SEGMENTS[1]["text"],
    ]
    expected_after = [
        "天枢 项目由合成团队甲介绍，Orion 计划下周上线。",
        "Orion 项目由合成团队甲介绍，天枢 计划下周上线。",
        "合成发言人乙确认，天枢 客户试点将按期启动。",
    ]
    for index in range(rows.count()):
        text = rows.nth(index).inner_text()
        assert f"原文：{expected_before[index]}" in text
        assert f"修订：{expected_after[index]}" in text
    assert "找到 3 处匹配" in page.locator("#replacement-status").inner_text()
    save_screenshot(page, screenshot_dir, "01-预览-三处命中.png")

    player = page.locator("#audio-player")
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1 && document.querySelector('#audio-player').duration > 0",
        timeout=30_000,
    )
    rows.nth(2).locator(".replacement-seek").click()
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return Math.abs(player.currentTime - 1.8) < 0.1 && !player.paused;
        }""",
        timeout=15_000,
    )
    player.evaluate("element => element.pause()")
    return [
        rows.nth(index).locator("input[data-match-id]").get_attribute("data-match-id") or ""
        for index in range(rows.count())
    ]


def verify_cancel_and_no_match(
    page: Page,
    base_url: str,
    screenshot_dir: Path,
) -> dict[str, Any]:
    verify_preview_rows(page, screenshot_dir)
    page.locator("#cancel-replacement-preview").click()
    page.wait_for_function(
        "document.querySelectorAll('#correction-preview .replacement-row').length === 0"
    )
    cancel_status = page.locator("#replacement-status").inner_text()
    assert "已取消预览，未应用任何更正" in cancel_status
    assert page.locator("#apply-corrections").is_hidden()
    save_screenshot(page, screenshot_dir, "02-取消预览-未应用.png")
    before_no_match = get_json(f"{base_url}/api/transcript")
    assert segment_core(before_no_match["segments"]) == segment_core(ORIGINAL_SEGMENTS)
    assert before_no_match["can_undo"] is False

    page.locator("#replace-find").fill("NoSuchSyntheticTerm")
    page.locator("#replace-with").fill("天枢")
    page.locator("#preview-replacement").click()
    page.wait_for_function(
        "document.querySelector('#replacement-status').textContent.includes('找到 0 处匹配')"
    )
    assert page.locator("#correction-preview .replacement-row").count() == 0
    assert page.locator("#apply-corrections").is_hidden()
    save_screenshot(page, screenshot_dir, "03-无匹配-零处命中.png")
    after_no_match = get_json(f"{base_url}/api/transcript")
    assert segment_core(after_no_match["segments"]) == segment_core(ORIGINAL_SEGMENTS)
    assert after_no_match["can_undo"] is False
    return {
        "cancel_status": cancel_status,
        "cancelled_without_changes": True,
        "no_match_status": page.locator("#replacement-status").inner_text(),
        "no_match_count": 0,
        "no_match_without_changes": True,
    }


def verify_apply_and_refresh(
    page: Page,
    base_url: str,
    screenshot_dir: Path,
) -> dict[str, Any]:
    match_ids = verify_preview_rows(page, screenshot_dir)
    rows = page.locator("#correction-preview .replacement-row")
    first_label = rows.nth(0).locator("label.replacement-copy")
    first_checkbox = rows.nth(0).locator("input[data-match-id]")
    first_label.click()
    assert not first_checkbox.is_checked(), "点击命中原文应取消该处勾选。"
    first_label.click()
    assert first_checkbox.is_checked(), "再次点击命中预览应恢复该处勾选。"
    rows.nth(1).locator("input[data-match-id]").uncheck()
    selected_ids = [
        rows.nth(index).locator("input[data-match-id]").get_attribute("data-match-id")
        for index in range(rows.count())
        if rows.nth(index).locator("input[data-match-id]").is_checked()
    ]
    assert selected_ids == [match_ids[0], match_ids[2]], "选中的两处命中与预期不符。"
    save_screenshot(page, screenshot_dir, "04-确认前-选择两处.png")

    page.locator("#apply-corrections").click()
    page.wait_for_function(
        "document.querySelector('#replacement-status').textContent.includes('已修正 2 处')"
    )
    assert page.locator("#replacement-status").inner_text() == "已修正 2 处。"
    assert page.locator("#undo-correction").is_enabled()
    record, markers = verify_api_record(base_url, CORRECTED_SEGMENTS)
    assert record["can_undo"] is True
    save_screenshot(page, screenshot_dir, "05-确认-实际修正两处.png", full_page=True)

    page.reload(wait_until="networkidle")
    load_and_verify_page(page, CORRECTED_SEGMENTS)
    refreshed_record, refreshed_markers = verify_api_record(base_url, CORRECTED_SEGMENTS)
    assert refreshed_record["can_undo"] is True
    assert refreshed_markers == markers
    save_screenshot(page, screenshot_dir, "06-刷新后-正文与书签.png", full_page=True)
    return {
        "preview_count": 3,
        "selected_count": len(selected_ids),
        "selected_match_ids": selected_ids,
        "excluded_match_id": match_ids[1],
        "applied_count": 2,
        "saved_segments": segment_core(record["segments"]),
        "chapter_markers": markers,
        "refresh_persistence_verified": True,
    }


def export_subtitles(page: Page, downloads_dir: Path, screenshot_dir: Path) -> dict[str, str]:
    exports: dict[str, str] = {}
    expected_cues = [
        "00:00:00,000 --> 00:00:01,800\n合成发言人甲：天枢 项目由合成团队甲介绍，Orion 计划下周上线。",
        "00:00:01,800 --> 00:00:04,160\n合成发言人乙：合成发言人乙确认，天枢 客户试点将按期启动。",
    ]
    for format_name, extension, timestamp_marker in (
        ("srt", "srt", ","),
        ("vtt", "vtt", "."),
    ):
        page.locator("#export-format").select_option(format_name)
        with page.expect_download(timeout=30_000) as download_event:
            page.locator(".export-button").click()
        destination = downloads_dir / f"transcript.{extension}"
        download_event.value.save_as(destination)
        subtitle = destination.read_text(encoding="utf-8")
        converted_cues = [cue.replace(",", timestamp_marker) for cue in expected_cues]
        if format_name == "vtt":
            assert subtitle.startswith("WEBVTT\n\n"), "VTT 文件缺少标准头部。"
        for cue in converted_cues:
            assert cue in subtitle, f"{format_name.upper()} 字幕正文或时间码不符：{cue}"
        assert subtitle.count(" --> ") == 2, f"{format_name.upper()} 片段数量有误。"
        exports[format_name] = subtitle
        save_screenshot(
            page,
            screenshot_dir,
            "07-导出-SRT.png" if format_name == "srt" else "08-导出-WebVTT.png",
            full_page=True,
        )
    return exports


def verify_restart(page: Page, base_url: str, screenshot_dir: Path) -> dict[str, Any]:
    page.reload(wait_until="networkidle")
    load_and_verify_page(page, CORRECTED_SEGMENTS)
    assert page.locator("#undo-correction").is_enabled()
    record, markers = verify_api_record(base_url, CORRECTED_SEGMENTS)
    assert record["can_undo"] is True
    save_screenshot(page, screenshot_dir, "09-服务重启后-正文与书签.png", full_page=True)
    return {
        "segments": segment_core(record["segments"]),
        "chapter_markers": markers,
        "can_undo": record["can_undo"],
        "persistence_after_service_restart_verified": True,
        "chapter_marker_associated_segment_id": "synthetic-segment-2",
    }


def run(evidence_dir: Path) -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到随附脱敏冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke` 后重试。"
        ) from error

    evidence_dir.mkdir(parents=True, exist_ok=True)
    screenshot_dir = evidence_dir / "screenshots"
    downloads_dir = evidence_dir / "exports"
    screenshot_dir.mkdir(exist_ok=True)
    downloads_dir.mkdir(exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="meeting-terminology-correction-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        data_dir.mkdir()
        prepare_saved_meeting(data_dir)

        environment = os.environ.copy()
        environment["TMPDIR"] = str(temp_dir)
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        browser_errors: list[str] = []
        app: subprocess.Popen[bytes] | None = None

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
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
            try:
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_function(
                    "document.querySelectorAll('#segment-list .segment').length === 2"
                )
                assert page.locator("#file-name").inner_text() == MEETING_NAME
                original_record, original_markers = verify_api_record(
                    base_url, ORIGINAL_SEGMENTS
                )
                assert original_record["can_undo"] is False
                assert original_markers == [CHAPTER_MARKER]

                no_match_result = verify_cancel_and_no_match(
                    page, base_url, screenshot_dir
                )
                correction_result = verify_apply_and_refresh(
                    page, base_url, screenshot_dir
                )
                exports = export_subtitles(page, downloads_dir, screenshot_dir)

                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                restart_result = verify_restart(page, base_url, screenshot_dir)
                assert not browser_errors, "浏览器或服务端错误：\n" + "\n".join(browser_errors)

                result = {
                    "scenario": "隔离合成会议：预览、取消、无匹配、部分确认、刷新、重启和导出",
                    "synthetic_data_only": True,
                    "asr_invoked": False,
                    "meeting_name": MEETING_NAME,
                    "original_segments": segment_core(ORIGINAL_SEGMENTS),
                    "preview_count": correction_result["preview_count"],
                    **no_match_result,
                    **correction_result,
                    "exports": {
                        "srt": {
                            "path": "exports/transcript.srt",
                            "verified_cue_count": exports["srt"].count(" --> "),
                        },
                        "vtt": {
                            "path": "exports/transcript.vtt",
                            "verified_cue_count": exports["vtt"].count(" --> "),
                        },
                    },
                    "restart": restart_result,
                    "browser_errors": browser_errors,
                    "screenshots": sorted(path.name for path in screenshot_dir.glob("*.png")),
                }
                (evidence_dir / "result.json").write_text(
                    json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            finally:
                if app is not None and app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.is_file():
                    shutil.copyfile(log_path, evidence_dir / "server.log")

    print(
        "通过：隔离合成会议命中 3 处、取消和无匹配未修改、确认修正 2 处；"
        f"刷新、服务重启及 SRT/VTT 已核验。证据：{evidence_dir}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=ROOT / "evidence" / "terminology-correction-round2",
        help="截图、服务日志和导出字幕的持久化目录",
    )
    args = parser.parse_args()
    if not args.evidence_dir.is_absolute():
        args.evidence_dir = ROOT / args.evidence_dir
    args.evidence_dir = args.evidence_dir.resolve()
    return args


if __name__ == "__main__":
    run(parse_args().evidence_dir)
