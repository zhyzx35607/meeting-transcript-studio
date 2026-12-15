"""在真实浏览器中验证已保存会议记录可离线打开并导出 Markdown。

运行前安装 browser-smoke 依赖，并将 Playwright 指向已安装的 Chromium：
    uv sync --extra browser-smoke
    export PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright"
    uv run python scripts/smoke_offline_meeting_record.py

脚本使用脱敏转写和本地 WAV 夹具，不上传录音或调用外部服务。
"""

from __future__ import annotations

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
MEETING_NAME = "离线会议记录冒烟"


def seed_meeting(data_dir: Path) -> tuple[str, dict[str, object]]:
    fixture = json.loads(TRANSCRIPT_FIXTURE.read_text(encoding="utf-8"))
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{meeting_id}.wav"
    shutil.copyfile(RECORDING, meeting_dir / audio_name)
    segments = fixture["segments"]
    record: dict[str, object] = {
        "segments": segments,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": list(dict.fromkeys(
            segment["speaker"] for segment in segments if segment.get("speaker")
        )),
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": fixture["audio_duration"],
        "meeting_name": MEETING_NAME,
        "meeting_date": "2026-12-15",
        "minutes_summary": "",
    }
    (meeting_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meeting_id, record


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
        f"选择离线会议失败：{result}"
    )
    page.reload(wait_until="networkidle")


def timestamp(seconds: float) -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02}:{milliseconds:03}"


def expected_markdown(segments: list[dict[str, object]]) -> str:
    lines = ["# 会议转写", ""]
    for segment in segments:
        speaker = str(segment.get("speaker") or "未标注").strip()
        text = str(segment.get("text") or "").strip()
        lines.extend(
            [
                (
                    f"**{timestamp(float(segment['start']))}–"
                    f"{timestamp(float(segment['end']))}** {speaker}：{text}"
                ),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def expected_saved_segments(
    segments: list[dict[str, object]],
) -> list[dict[str, object]]:
    return [
        {
            **segment,
            "translation": segment.get("translation") or "",
            "translation_language": segment.get("translation_language") or "",
        }
        for segment in segments
    ]


def verify_record_and_export(
    page: Page,
    meeting_id: str,
    record: dict[str, object],
    downloads: Path,
) -> None:
    select_meeting(page, meeting_id)
    expected_segments = record["segments"]
    rows = page.locator("#segment-list .segment")
    page.wait_for_function(
        "expected => document.querySelectorAll('#segment-list .segment').length === expected",
        arg=len(expected_segments),
    )
    assert rows.count() == len(expected_segments)
    for index, segment in enumerate(expected_segments):
        actual_text = rows.nth(index).locator(".segment-text").inner_text().strip()
        assert actual_text == segment["text"], (
            f"离线会议片段 {index} 不符：{actual_text!r} != {segment['text']!r}"
        )
    assert not page.locator("#status").evaluate(
        "element => element.classList.contains('error')"
    ), f"页面报告错误：{page.locator('#status').inner_text().strip()}"

    page.locator("#export-format").select_option("md")
    with page.expect_download(timeout=30_000) as download_event:
        page.locator(".export-button").click()
    download = download_event.value
    assert download.suggested_filename == "会议记录.md", (
        f"导出文件名不符：{download.suggested_filename}"
    )
    download_path = downloads / "offline-meeting.md"
    download.save_as(download_path)
    actual_markdown = download_path.read_text(encoding="utf-8")
    expected = expected_markdown(expected_segments)
    assert actual_markdown == expected, (
        f"Markdown 导出内容不符：\n{actual_markdown}\n!=\n{expected}"
    )


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到离线冒烟录音：{RECORDING}")
    if not TRANSCRIPT_FIXTURE.is_file():
        raise FileNotFoundError(f"找不到脱敏转写夹具：{TRANSCRIPT_FIXTURE}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke`，并将 "
            "PLAYWRIGHT_BROWSERS_PATH 指向已安装的 Chromium 浏览器目录。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="offline-meeting-record-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        meeting_id, record = seed_meeting(data_dir)
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        app = None

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            browser_errors: list[str] = []
            loopback_responses: list[tuple[str, int]] = []
            blocked_external_requests: list[str] = []

            def route_request(route: Route) -> None:
                request_url = route.request.url
                hostname = urlsplit(request_url).hostname
                if hostname not in {"127.0.0.1", "localhost"}:
                    blocked_external_requests.append(request_url)
                    route.abort()
                    return
                route.continue_()

            context.route("**/*", route_request)
            page.on(
                "console",
                lambda message: browser_errors.append(f"console.error: {message.text}")
                if message.type == "error"
                else None,
            )
            page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
            page.on(
                "response",
                lambda response: (
                    loopback_responses.append(
                        (urlsplit(response.url).path, response.status)
                    )
                    if urlsplit(response.url).hostname in {"127.0.0.1", "localhost"}
                    else None,
                    browser_errors.append(f"HTTP {response.status}: {response.url}")
                    if response.status >= 500
                    else None,
                ),
            )
            try:
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                verify_record_and_export(page, meeting_id, record, downloads)

                successful_paths = {
                    path
                    for path, status in loopback_responses
                    if 200 <= status < 300
                }
                required_paths = {"/", "/api/transcript", "/api/transcript/save", "/api/export"}
                missing_paths = required_paths - successful_paths
                assert not missing_paths, f"未观察到成功的本地请求：{sorted(missing_paths)}"
                assert not browser_errors, (
                    "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                    + "\n".join(browser_errors)
                )
                assert not blocked_external_requests, (
                    "离线冒烟期间尝试访问外部网络：\n"
                    + "\n".join(blocked_external_requests)
                )
                persisted = json.loads(
                    (data_dir / "meetings" / meeting_id / "transcript.json").read_text(
                        encoding="utf-8"
                    )
                )
                assert persisted["segments"] == expected_saved_segments(record["segments"]), (
                    "导出前保存后，会议转写片段发生变化。"
                )
            finally:
                if app is not None and app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print("通过：离线会议记录显示、保存及 Markdown 导出内容均符合预期。")


if __name__ == "__main__":
    run()
