"""用真实 Chromium 验证跨会议搜索结果可打开并持续恢复已保存记录。"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import tempfile
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode, urlsplit

from smoke_meeting_transcript_quotes import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


ARCHIVED_NAME = "archived-meeting.vtt"
CURRENT_NAME = "current-meeting.vtt"
ARCHIVED_TEXT = "归档会议重开验证专用原文。"
ARCHIVED_OTHER_TEXT = "另一位发言人的字幕不应出现在筛选下载中。"
ARCHIVED_SPEAKER = "林岚"
ARCHIVED_OTHER_SPEAKER = "周宁"
CURRENT_TEXT = "当前会议用于切换验证的原文。"


def import_subtitle(
    base_url: str, filename: str, segments: list[tuple[str, str | None]]
) -> dict[str, Any]:
    boundary = "meeting-result-reopen-smoke"
    cues = ["WEBVTT"]
    expected = []
    for index, (text, speaker) in enumerate(segments):
        start = 1 + index * 3
        end = start + 2
        caption = f"<v {speaker}>{text}</v>" if speaker else text
        cues.append(f"00:00:{start:02}.000 --> 00:00:{end:02}.000\n{caption}")
        expected.append(
            {"start": float(start), "end": float(end), "text": text, "speaker": speaker}
        )
    content = ("\n\n".join(cues) + "\n").encode("utf-8")
    body = (
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            "Content-Type: text/vtt\r\n\r\n"
        ).encode("ascii")
        + content
        + f"\r\n--{boundary}--\r\n".encode("ascii")
    )
    request = urllib.request.Request(
        f"{base_url}/api/transcribe",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read())
    assert result.get("meeting_name") == filename, f"导入会议名称不符：{result!r}"
    assert isinstance(result.get("meeting_id"), str) and result["meeting_id"], (
        f"导入会议缺少有效 ID：{result!r}"
    )
    assert result.get("segments") == expected, f"字幕导入片段不符：{result!r}"
    assert result.get("audio_available") is False, "字幕导入不应产生录音。"
    return result


def wait_for_meeting(page: Page, meeting: dict[str, Any]) -> None:
    page.wait_for_function(
        """async expected => {
          const response = await fetch(
            `/api/transcript?meeting=${encodeURIComponent(expected.meeting_id)}`,
          );
          if (!response.ok) return false;
          const transcript = await response.json();
          const rows = [...document.querySelectorAll('#segment-list .segment-text')];
          const urlMeeting = new URLSearchParams(location.search).get('meeting');
          return transcript.meeting_id === expected.meeting_id
            && urlMeeting === expected.meeting_id
            && transcript.segments.length === expected.segments.length
            && expected.segments.every((segment, index) =>
              transcript.segments[index].start === segment.start
              && transcript.segments[index].end === segment.end
              && transcript.segments[index].text === segment.text
              && transcript.segments[index].speaker === segment.speaker
              && rows[index]?.textContent === segment.text);
        }""",
        arg={"meeting_id": meeting["meeting_id"], "segments": meeting["segments"]},
        timeout=30_000,
    )


def monitor_page(
    page: Page, browser_errors: list[str], transcription_requests: list[str]
) -> None:
    page.set_default_timeout(30_000)

    def record_console(message: Any) -> None:
        if message.type != "error":
            return
        location = message.location or {}
        if urlsplit(location.get("url", "")).path == "/api/meetings/select":
            return
        browser_errors.append(f"console.error: {message.text}")

    page.on("console", record_console)
    page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
    page.on(
        "request",
        lambda request: transcription_requests.append(request.url)
        if request.url.split("?", 1)[0].endswith(
            ("/api/transcribe", "/api/transcription/retry")
        )
        else None,
    )
    def record_response(response: Any) -> None:
        expected_missing_selection = (
            response.status == 404
            and response.request.method == "POST"
            and urlsplit(response.url).path == "/api/meetings/select"
        )
        if response.status >= 400 and not expected_missing_selection:
            browser_errors.append(f"HTTP {response.status}: {response.url}")

    page.on("response", record_response)


def meeting_result_url(
    base_url: str, meeting_id: str, *, speaker: str = "all", format_name: str = "txt"
) -> str:
    query = urlencode({"meeting": meeting_id, "speaker": speaker, "format": format_name})
    return f"{base_url}/?{query}"


def run() -> Path:
    tmpdir_value = os.environ.get("TMPDIR")
    if not tmpdir_value:
        raise RuntimeError("请先将 TMPDIR 设置为临时工作目录。")
    tmpdir = Path(tmpdir_value).resolve()
    tmpdir.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先安装 browser-smoke 依赖；本脚本不会安装依赖或浏览器。"
        ) from error

    output_dir = Path(tempfile.mkdtemp(prefix="meeting-result-reopen-smoke-", dir=tmpdir))
    print(f"截图和日志目录：{output_dir}", flush=True)
    browser_errors: list[str] = []
    transcription_requests: list[str] = []
    with tempfile.TemporaryDirectory(prefix="meeting-result-reopen-data-", dir=tmpdir) as temporary:
        data_dir = Path(temporary) / "meeting-data"
        data_dir.mkdir()
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["PYTHONUNBUFFERED"] = "1"
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = output_dir / "server.log"
        process, log_file = start_app(port, environment, log_path)
        try:
            wait_for_server(process, base_url, log_path)
            archived = import_subtitle(
                base_url,
                ARCHIVED_NAME,
                [
                    (ARCHIVED_TEXT, ARCHIVED_SPEAKER),
                    (ARCHIVED_OTHER_TEXT, ARCHIVED_OTHER_SPEAKER),
                ],
            )
            current = import_subtitle(
                base_url, CURRENT_NAME, [(CURRENT_TEXT, ARCHIVED_SPEAKER)]
            )
            assert archived["meeting_id"] != current["meeting_id"], "导入会议 ID 应互不相同。"
            (output_dir / "seeded-meetings.json").write_text(
                json.dumps({"archived": archived, "current": current}, ensure_ascii=False, indent=2)
                + "\n",
                encoding="utf-8",
            )

            with sync_playwright() as playwright:
                executable = Path(playwright.chromium.executable_path)
                if not executable.is_file():
                    raise RuntimeError(
                        f"找不到已安装的 Chromium：{executable}；"
                        "请检查 PLAYWRIGHT_BROWSERS_PATH，本脚本不会下载浏览器。"
                    )
                browser = playwright.chromium.launch(headless=True)
                try:
                    context = browser.new_context(
                        accept_downloads=True, viewport={"width": 1440, "height": 1000}
                    )
                    page = context.new_page()
                    monitor_page(page, browser_errors, transcription_requests)
                    page.context.add_cookies(
                        [
                            {
                                "name": "MTS_MEETING_ID",
                                "value": current["meeting_id"],
                                "url": base_url,
                            }
                        ]
                    )
                    page.goto(base_url, wait_until="networkidle")
                    wait_for_meeting(page, current)
                    page.wait_for_function(
                        "expected => [...document.querySelector('#meeting-search-meeting').options]"
                        ".some(option => option.value === expected)",
                        arg=archived["meeting_id"],
                    )
                    page.screenshot(path=str(output_dir / "切换前当前会议.png"), full_page=True)

                    page.locator("#meeting-search-query").fill(ARCHIVED_TEXT)
                    page.wait_for_function(
                        """expected => {
                          const results = [...document.querySelectorAll(
                            '#meeting-search-results .meeting-search-result',
                          )];
                          return results.length === 1
                            && results[0].dataset.meetingId === expected;
                        }""",
                        arg=archived["meeting_id"],
                    )
                    page.locator("#meeting-search-results .meeting-search-result").click()
                    wait_for_meeting(page, archived)
                    page.wait_for_function(
                        "expected => new URLSearchParams(location.search).get('meeting') === expected",
                        arg=archived["meeting_id"],
                    )
                    assert page.url.startswith(f"{base_url}/?"), f"结果 URL 路径不符：{page.url}"
                    assert page.locator("#speaker-filter").input_value() == "all", (
                        "打开归档会议后发言人筛选未重置。"
                    )
                    assert page.locator("#speaker-export-format").input_value() == "txt", (
                        "打开归档会议后导出格式未重置。"
                    )
                    page.screenshot(path=str(output_dir / "跨会议结果重新打开.png"), full_page=True)

                    page.reload(wait_until="networkidle")
                    wait_for_meeting(page, archived)
                    page.screenshot(path=str(output_dir / "刷新后会议记录.png"), full_page=True)

                    page.locator("#speaker-filter").select_option(
                        f"speaker:{ARCHIVED_SPEAKER}"
                    )
                    page.locator("#speaker-export-format").select_option("vtt")
                    page.wait_for_function(
                        """() => {
                          const query = new URLSearchParams(location.search);
                          return query.get('speaker') === '林岚'
                            && query.get('format') === 'vtt';
                        }"""
                    )
                    page.reload(wait_until="networkidle")
                    wait_for_meeting(page, archived)
                    assert page.locator("#speaker-filter").input_value() == (
                        f"speaker:{ARCHIVED_SPEAKER}"
                    ), "刷新后未恢复发言人筛选。"
                    assert page.locator("#speaker-export-format").input_value() == "vtt", (
                        "刷新后未恢复字幕导出格式。"
                    )
                    with page.expect_download() as download_event:
                        page.locator("#speaker-export").click()
                    downloaded = output_dir / "归档会议-林岚.vtt"
                    download_event.value.save_as(downloaded)
                    subtitle = downloaded.read_text(encoding="utf-8")
                    assert "00:00:01.000 --> 00:00:03.000" in subtitle, (
                        f"筛选导出未保留实际字幕时间戳：{subtitle!r}"
                    )
                    assert ARCHIVED_TEXT in subtitle, f"筛选导出正文不符：{subtitle!r}"
                    assert ARCHIVED_OTHER_TEXT not in subtitle, (
                        f"筛选导出混入其他发言人的正文：{subtitle!r}"
                    )

                    reopened = context.new_page()
                    monitor_page(reopened, browser_errors, transcription_requests)
                    reopened.goto(page.url, wait_until="networkidle")
                    wait_for_meeting(reopened, archived)
                    assert reopened.locator("#speaker-filter").input_value() == (
                        f"speaker:{ARCHIVED_SPEAKER}"
                    ), "同 URL 新页面未恢复发言人筛选。"
                    assert reopened.locator("#speaker-export-format").input_value() == "vtt", (
                        "同 URL 新页面未恢复字幕导出格式。"
                    )

                    current_page = context.new_page()
                    monitor_page(current_page, browser_errors, transcription_requests)
                    current_page.goto(
                        meeting_result_url(base_url, current["meeting_id"]),
                        wait_until="networkidle",
                    )
                    wait_for_meeting(current_page, current)
                    assert current_page.locator("#speaker-filter").input_value() == "all", (
                        "打开另一个会议时未隔离发言人筛选状态。"
                    )
                    assert current_page.locator("#speaker-export-format").input_value() == "txt", (
                        "打开另一个会议时未隔离字幕格式状态。"
                    )

                    with reopened.expect_download() as download_event:
                        reopened.locator("#speaker-export").click()
                    cross_page_download = output_dir / "跨页面会议隔离-林岚.vtt"
                    download_event.value.save_as(cross_page_download)
                    cross_page_subtitle = cross_page_download.read_text(encoding="utf-8")
                    assert ARCHIVED_TEXT in cross_page_subtitle, (
                        f"另一页面切换会议后，归档会议下载内容不符：{cross_page_subtitle!r}"
                    )
                    assert ARCHIVED_OTHER_TEXT not in cross_page_subtitle, (
                        f"另一页面切换会议后，归档会议字幕混入其他发言人：{cross_page_subtitle!r}"
                    )

                    direct_link_context = browser.new_context()
                    try:
                        direct_link_page = direct_link_context.new_page()
                        monitor_page(
                            direct_link_page, browser_errors, transcription_requests
                        )
                        direct_link_page.goto(
                            meeting_result_url(
                                base_url,
                                archived["meeting_id"],
                                speaker=ARCHIVED_SPEAKER,
                                format_name="vtt",
                            ),
                            wait_until="networkidle",
                        )
                        wait_for_meeting(direct_link_page, archived)
                        assert direct_link_page.locator("#speaker-filter").input_value() == (
                            f"speaker:{ARCHIVED_SPEAKER}"
                        ), "直接打开结果 URL 后未恢复发言人筛选。"
                        assert direct_link_page.locator("#speaker-export-format").input_value() == "vtt", (
                            "直接打开结果 URL 后未恢复字幕导出格式。"
                        )
                    finally:
                        direct_link_context.close()

                    current_page.locator("#meeting-search-query").fill(ARCHIVED_TEXT)
                    current_page.wait_for_function(
                        """expected => {
                          const results = [...document.querySelectorAll(
                            '#meeting-search-results .meeting-search-result',
                          )];
                          return results.length === 1
                            && results[0].dataset.meetingId === expected;
                        }""",
                        arg=archived["meeting_id"],
                    )
                    shutil.rmtree(data_dir / "meetings" / archived["meeting_id"])
                    current_page.locator(
                        "#meeting-search-results .meeting-search-result"
                    ).click()
                    current_page.wait_for_function(
                        "document.querySelector('#meeting-search-status').textContent.includes('未找到该会议')"
                    )
                    invalid_link_context = browser.new_context()
                    try:
                        invalid_link_page = invalid_link_context.new_page()
                        monitor_page(
                            invalid_link_page, browser_errors, transcription_requests
                        )
                        invalid_link_page.goto(
                            meeting_result_url(base_url, archived["meeting_id"]),
                            wait_until="networkidle",
                        )
                        invalid_link_page.locator("#status").wait_for(state="visible")
                        error_text = invalid_link_page.locator("#status").inner_text()
                        assert "无法打开链接中的会议" in error_text and "未找到该会议" in error_text, (
                            f"缺失会议链接提示不符：{error_text!r}"
                        )
                        back_link = invalid_link_page.locator('#status a[href="/"]')
                        assert back_link.is_visible(), "缺失会议页面未提供返回工作台入口。"
                        back_link.click()
                        invalid_link_page.wait_for_url(f"{base_url}/")
                    finally:
                        invalid_link_context.close()
                    page.locator("#meeting-search-query").fill(CURRENT_TEXT)
                    page.wait_for_function(
                        """expected => {
                          const results = [...document.querySelectorAll(
                            '#meeting-search-results .meeting-search-result',
                          )];
                          return results.length === 1
                            && results[0].dataset.meetingId === expected;
                        }""",
                        arg=current["meeting_id"],
                    )
                    page.locator(
                        "#meeting-search-results .meeting-search-result"
                    ).click()
                    wait_for_meeting(page, current)
                    page.wait_for_function(
                        """() => document.querySelector('#speaker-filter')?.value === 'all'
                        && document.querySelector('#speaker-export-format')?.value === 'txt'
                        && !new URLSearchParams(location.search).has('speaker')
                        && !new URLSearchParams(location.search).has('format')"""
                    )
                    assert page.locator("#speaker-filter").input_value() == "all", (
                        "切换到另一会议后沿用了上一会议的发言人筛选。"
                    )
                    assert page.locator("#speaker-export-format").input_value() == "txt", (
                        "切换到另一会议后沿用了上一会议的字幕格式。"
                    )
                    page.screenshot(path=str(output_dir / "切换会议后筛选已重置.png"), full_page=True)
                    assert not browser_errors, "浏览器出现错误：\n" + "\n".join(browser_errors)
                    assert not transcription_requests, (
                        "重开会议时触发了转写请求：\n" + "\n".join(transcription_requests)
                    )
                except Exception:
                    with contextlib.suppress(Exception):
                        page.screenshot(path=str(output_dir / "失败.png"), full_page=True)
                    raise
                finally:
                    context.close()
                    browser.close()
        finally:
            (output_dir / "browser-errors.json").write_text(
                json.dumps(browser_errors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            (output_dir / "transcription-requests.json").write_text(
                json.dumps(transcription_requests, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            stop_app(process, log_file)
    print(
        "真实 Chromium 冒烟通过：结果路由可刷新并跨页面恢复，筛选字幕下载保持正文与时间戳，"
        "会议隔离及缺失会议返回行为正常。"
    )
    return output_dir


if __name__ == "__main__":
    run()
