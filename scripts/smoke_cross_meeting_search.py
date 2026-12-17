"""用真实录音验证跨会议搜索、原声定位和转写编辑同步。

运行示例：
    uv run python scripts/smoke_cross_meeting_search.py --fixtures
    uv run python scripts/smoke_cross_meeting_search.py \
      --recording ./会议一.wav --recording ./会议二.wav --query 发布计划

默认模式使用两段有权处理的录音并现场转写；--fixtures 使用项目内授权样例及配对转写，
在隔离的临时数据目录运行真实网页和 Chromium，不下载或运行语音识别模型。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
TRANSCRIPTION_TIMEOUT_MS = 900_000
FIXTURE_MEETINGS = (
    {
        "id": "0" * 32,
        "name": "肯尼迪就职演说片段",
        "date": "1961-01-20",
        "transcript": "short-transcript.json",
    },
    {
        "id": "1" * 32,
        "name": "Orion 产品演示会",
        "date": "2026-04-10",
        "transcript": "search-and-correction-transcript.json",
    },
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="验证跨会议搜索、原声回听和转写修改。"
    )
    parser.add_argument(
        "--recording",
        action="append",
        type=Path,
        default=[],
        help="会议录音路径；现场转写模式须提供两次，且两段转写都应包含 --query。",
    )
    parser.add_argument(
        "--fixtures",
        action="store_true",
        help="使用项目内已授权的真实音频及配对转写，不运行语音识别模型。",
    )
    parser.add_argument("--query", default="or", help="要在两场会议中搜索的转写关键词（默认：or）。")
    args = parser.parse_args()
    if args.fixtures and args.recording:
        parser.error("--fixtures 与 --recording 不能同时使用。")
    if not args.fixtures and len(args.recording) != 2:
        parser.error("请通过 --recording 恰好提供两段有授权的会议录音。")
    if not args.query.strip():
        parser.error("--query 不能为空。")
    for recording in args.recording:
        if not recording.is_file():
            parser.error(f"找不到录音文件：{recording}")
    return args


def prepare_fixture_meetings(data_dir: Path) -> None:
    fixture_dir = ROOT / "tests" / "fixtures"
    for fixture in FIXTURE_MEETINGS:
        meeting_dir = data_dir / "meetings" / str(fixture["id"])
        meeting_dir.mkdir(parents=True)
        transcript_path = fixture_dir / str(fixture["transcript"])
        transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
        recording = fixture_dir / str(transcript["recording"])
        audio_name = f"audio-{fixture['id']}{recording.suffix.lower()}"
        shutil.copyfile(recording, meeting_dir / audio_name)
        segments = transcript["segments"]
        speakers = list(dict.fromkeys(
            str(segment["speaker"])
            for segment in segments
            if segment.get("speaker")
        ))
        record = {
            "segments": segments,
            "speakers": speakers,
            "meeting_name": fixture["name"],
            "meeting_date": fixture["date"],
            "audio_source": audio_name,
            "audio_duration": transcript["audio_duration"],
        }
        (meeting_dir / "transcript.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )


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


def get_json(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=20) as response:
        return json.loads(response.read())


def post_json(url: str, payload: dict[str, object]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read())


def wait_for_transcription(page: Page, recording: Path) -> None:
    page.locator("#file-input").set_input_files(recording)
    try:
        page.wait_for_function(
            """() => document.querySelector('#status').textContent.includes('正在转写录音')""",
            timeout=30_000,
        )
        page.wait_for_function(
            r"""() => {
              const status = document.querySelector('#status');
              return status.classList.contains('error') || /^转写完成，共 \d+ 段。$/.test(status.textContent.trim());
            }""",
            timeout=TRANSCRIPTION_TIMEOUT_MS,
        )
    except Exception as error:
        raise RuntimeError(
            f"真实转写未在时限内完成：{recording.name}。请检查本机模型权重、解码器和服务日志。"
        ) from error
    status = page.locator("#status")
    if status.evaluate("element => element.classList.contains('error')"):
        raise RuntimeError(f"真实转写失败（{recording.name}）：{status.inner_text().strip()}")
    if page.locator("#segment-list .segment").count() == 0:
        raise RuntimeError(f"真实转写没有生成片段（{recording.name}）。")
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1 "
        "|| document.querySelector('#video-player').readyState >= 1",
        timeout=30_000,
    )


def meetings(base_url: str) -> list[dict[str, Any]]:
    return list(get_json(f"{base_url}/api/meetings")["meetings"])


def wait_for_meeting_count(page: Page, base_url: str, expected: int) -> list[dict[str, Any]]:
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/meetings');
          const data = await response.json();
          return data.meetings.length === expected;
        }""",
        arg=expected,
        timeout=30_000,
    )
    result = meetings(base_url)
    assert len(result) == expected, f"会议列表数量错误：预期 {expected}，实际 {len(result)}。"
    return result


def all_search_results(base_url: str, query: str, **filters: str) -> list[dict[str, Any]]:
    payload: dict[str, object] = {"query": query, **filters}
    return list(post_json(f"{base_url}/api/search/all", payload)["results"])


def wait_for_search_results(page: Page, expected: list[dict[str, Any]]) -> None:
    page.wait_for_function(
        """expected => {
          const buttons = Array.from(document.querySelectorAll('#meeting-search-results [data-search-result]'));
          return buttons.length === expected.length && expected.every((item, index) => {
            const button = buttons[index];
            return button.dataset.meetingId === item.meeting_id
              && Math.abs(Number(button.dataset.start) - Number(item.start)) < 0.01;
          });
        }""",
        arg=expected,
        timeout=30_000,
    )


def validate_search_ui(
    page: Page,
    base_url: str,
    query: str,
    expected: list[dict[str, Any]],
) -> None:
    wait_for_search_results(page, expected)
    buttons = page.locator("#meeting-search-results [data-search-result]")
    for index, result in enumerate(expected):
        button = buttons.nth(index)
        assert button.get_attribute("data-meeting-id") == result["meeting_id"]
        assert math.isclose(
            float(button.get_attribute("data-start") or "nan"), float(result["start"]), abs_tol=0.01
        ), "结果按钮的定位时间与搜索接口不一致。"
        button_text = button.inner_text()
        assert result["meeting_name"] in button_text, "搜索结果没有显示所属会议名称。"
        rendered_context = button.locator(".meeting-search-result-context").inner_text()
        expected_context = str(result["context"]).replace("⟦", "").replace("⟧", "")
        assert rendered_context.strip() == expected_context.strip(), (
            "搜索结果没有显示匹配片段的原文上下文。"
        )
        if result.get("meeting_date"):
            assert str(result["meeting_date"]) in button_text, "搜索结果没有显示会议日期。"
        if result.get("timestamp_available"):
            total_seconds = math.floor(float(result["start"]))
            expected_time = f"{total_seconds // 60:02d}:{total_seconds % 60:02d}"
            shown_time = button.locator(".meeting-search-result-time").inner_text()
            assert shown_time == expected_time, "搜索结果显示的时间点与命中片段不符。"
        speaker = str(result.get("speaker") or "").strip()
        if speaker:
            assert speaker in button_text, "搜索结果没有沿用转写中的发言人显示名称。"
        marks = button.locator("mark.search-match")
        assert marks.count() > 0, "搜索结果没有用高亮标记显示关键词。"
        assert any(query.casefold() in marks.nth(mark_index).inner_text().casefold()
                   for mark_index in range(marks.count())), "高亮内容与搜索关键词不符。"


def filter_search_and_verify(
    page: Page,
    base_url: str,
    query: str,
    meetings_list: list[dict[str, Any]],
    original: list[dict[str, Any]],
) -> None:
    first_meeting_id = str(meetings_list[0]["id"])
    page.locator("#meeting-search-meeting").select_option(value=first_meeting_id)
    filtered = all_search_results(base_url, query, meeting_id=first_meeting_id)
    assert filtered and {item["meeting_id"] for item in filtered} == {first_meeting_id}
    validate_search_ui(page, base_url, query, filtered)

    page.locator("#meeting-search-meeting").select_option(value="")
    date_values = sorted(
        str(item["meeting_date"]) for item in meetings_list if item.get("meeting_date")
    )
    assert len(date_values) == len(meetings_list), "会议记录缺少日期，无法验证日期筛选。"
    page.locator("#meeting-search-date-from").fill(date_values[0])
    page.locator("#meeting-search-date-to").fill(date_values[-1])
    dated = all_search_results(base_url, query, date_from=date_values[0], date_to=date_values[-1])
    assert dated == original, "覆盖两场会议日期的筛选改变了搜索命中。"
    validate_search_ui(page, base_url, query, dated)

    after_latest = (date.fromisoformat(date_values[-1]) + timedelta(days=1)).isoformat()
    page.locator("#meeting-search-date-from").fill(after_latest)
    page.locator("#meeting-search-date-to").fill("")
    outside_range = all_search_results(base_url, query, date_from=after_latest)
    assert not outside_range
    wait_for_search_results(page, outside_range)

    page.locator("#meeting-search-date-from").fill("")
    page.locator("#meeting-search-date-to").fill("")
    wait_for_search_results(page, original)


def click_result_and_check_playback(
    page: Page, result: dict[str, Any], result_index: int
) -> None:
    expected_start = float(result["start"])
    expected_meeting_id = str(result["meeting_id"])
    expected_segment_index = int(result["segment_index"])
    button = page.locator(
        f'#meeting-search-results [data-result-index="{result_index}"]'
    )
    assert button.count() == 1, "无法唯一定位要回听的搜索结果。"
    assert button.get_attribute("data-meeting-id") == expected_meeting_id
    assert math.isclose(
        float(button.get_attribute("data-start") or "nan"), expected_start, abs_tol=0.01
    )
    page.evaluate(
        """() => {
          window.__crossMeetingSeeked = null;
          for (const player of [document.querySelector('#audio-player'), document.querySelector('#video-player')]) {
            player.addEventListener('seeked', () => {
              window.__crossMeetingSeeked = { id: player.id, time: player.currentTime };
            }, { once: true });
          }
        }"""
    )
    button.click()
    page.wait_for_function(
        """async ({ meetingId, segmentIndex, text }) => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === meetingId
            && record.segments?.[segmentIndex]?.text === text;
        }""",
        arg={"meetingId": expected_meeting_id, "segmentIndex": expected_segment_index, "text": result["text"]},
        timeout=30_000,
    )
    page.wait_for_function("window.__crossMeetingSeeked !== null", timeout=30_000)
    seeked = page.evaluate("window.__crossMeetingSeeked")
    assert math.isclose(float(seeked["time"]), expected_start, abs_tol=0.15), (
        f"点击结果后的真实音频定位错误：{seeked['time']} != {expected_start}。"
    )
    page.wait_for_function(
        """({ playerId, start }) => {
          const player = document.querySelector(`#${playerId}`);
          return !player.paused && Math.abs(player.currentTime - start) < 1;
        }""",
        arg={"playerId": seeked["id"], "start": expected_start},
        timeout=30_000,
    )


def rename_result_speaker_and_verify_display(
    page: Page,
    base_url: str,
    query: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    meeting_id = str(result["meeting_id"])
    segment_index = int(result["segment_index"])
    source_name = "跨会议搜索验证说话人"
    display_name = "搜索结果显示姓名"

    page.locator("#new-speaker-name").fill(source_name)
    page.locator("#add-speaker").click()
    row = page.locator(f'.segment[data-index="{segment_index}"]')
    row.locator(".speaker-input").select_option(value=source_name)
    page.wait_for_function(
        """async ({ meetingId, segmentIndex, speaker }) => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === meetingId
            && record.segments?.[segmentIndex]?.speaker === speaker;
        }""",
        arg={"meetingId": meeting_id, "segmentIndex": segment_index, "speaker": source_name},
        timeout=30_000,
    )

    page.locator(f'#speaker-list [data-original-speaker="{source_name}"]').fill(display_name)
    page.locator("#apply-speaker-renames").click()
    page.wait_for_function(
        """async ({ meetingId, segmentIndex, speaker }) => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === meetingId
            && record.segments?.[segmentIndex]?.speaker === speaker;
        }""",
        arg={"meetingId": meeting_id, "segmentIndex": segment_index, "speaker": display_name},
        timeout=30_000,
    )
    updated_results = all_search_results(base_url, query)
    target = next(
        item
        for item in updated_results
        if item["meeting_id"] == meeting_id
        and int(item["segment_index"]) == segment_index
        and item["match"] == result["match"]
    )
    assert target["speaker"] == display_name, "跨会议搜索没有沿用保存后的发言人显示名称。"

    page.reload(wait_until="networkidle")
    page.wait_for_function(
        """async ({ meetingId, segmentIndex, speaker }) => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.meeting_id === meetingId
            && record.segments?.[segmentIndex]?.speaker === speaker;
        }""",
        arg={"meetingId": meeting_id, "segmentIndex": segment_index, "speaker": display_name},
        timeout=30_000,
    )
    page.locator("#meeting-search-query").fill(query)
    wait_for_search_results(page, updated_results)
    validate_search_ui(page, base_url, query, updated_results)
    return target


def edit_result_and_verify_search(
    page: Page,
    base_url: str,
    query: str,
    result: dict[str, Any],
    initial_results: list[dict[str, Any]],
) -> None:
    meeting_id = str(result["meeting_id"])
    segment_index = int(result["segment_index"])
    old_match = str(result["match"])
    original_text = str(result["text"])
    start = int(result["match_start"])
    end = int(result["match_end"])
    replacement = "跨会议校对验证词"
    assert old_match and original_text[start:end] == old_match
    edited_text = original_text[:start] + replacement + original_text[end:]

    row = page.locator(f'.segment[data-index="{segment_index}"]')
    row.locator('[data-action="edit"]').click()
    editor = row.locator('.segment-editor[data-field="text"]')
    editor.fill(edited_text)
    row.locator('[data-action="save-text"]').click()
    page.wait_for_function(
        """async ({ expected, index }) => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.segments?.[index]?.text === expected
            && !document.querySelector(`.segment[data-index="${index}"] .segment-editor`);
        }""",
        arg={"expected": edited_text, "index": segment_index},
        timeout=30_000,
    )
    updated_results = all_search_results(base_url, query)
    assert len(updated_results) == len(initial_results) - 1, (
        "保存编辑后，旧关键词的全局命中数没有准确减少一条。"
    )
    assert not any(
        item["meeting_id"] == meeting_id
        and int(item["segment_index"]) == segment_index
        and item["match_start"] == start
        for item in updated_results
    ), "保存编辑后，旧命中仍出现在对应会议和片段中。"
    revised_results = all_search_results(base_url, replacement)
    assert len(revised_results) == 1, "保存后的新关键词没有唯一命中已修改的片段。"
    assert revised_results[0]["meeting_id"] == meeting_id
    assert int(revised_results[0]["segment_index"]) == segment_index

    page.locator("#meeting-search-query").fill(query)
    wait_for_search_results(page, updated_results)
    page.locator("#meeting-search-query").fill(replacement)
    wait_for_search_results(page, revised_results)
    updated_button = page.locator("#meeting-search-results [data-search-result]").first
    assert replacement in updated_button.inner_text(), "页面没有显示已保存的新关键词。"


def run() -> None:
    args = parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke`，"
            "再运行 `uv run playwright install chromium`。"
        ) from error

    environment = os.environ.copy()
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="cross-meeting-search-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        environment["MTS_DATA_DIR"] = str(data_dir)
        if args.fixtures:
            prepare_fixture_meetings(data_dir)
        log_path = temp_dir / "server.log"
        app = start_app(port, environment, log_path)
        try:
            wait_for_server(app, base_url)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context()
                page = context.new_page()
                page.set_default_timeout(30_000)
                try:
                    browser_errors: list[str] = []
                    http_errors: list[str] = []
                    page.on(
                        "console",
                        lambda message: browser_errors.append(message.text)
                        if message.type == "error"
                        else None,
                    )
                    page.on("pageerror", lambda error: browser_errors.append(str(error)))
                    page.on(
                        "response",
                        lambda response: http_errors.append(
                            f"{response.status} {response.url}"
                        )
                        if response.status >= 500
                        else None,
                    )
                    page.goto(base_url, wait_until="networkidle")
                    if not args.fixtures:
                        for expected_count, recording in enumerate(args.recording, start=1):
                            wait_for_transcription(page, recording)
                            wait_for_meeting_count(page, base_url, expected_count)
                    meetings_list = wait_for_meeting_count(page, base_url, 2)
                    page.locator("#meeting-search-query").fill(args.query)
                    initial_results = all_search_results(base_url, args.query)
                    assert initial_results, f"两场会议都没有搜索到关键词：{args.query}"
                    assert {item["meeting_id"] for item in initial_results} == {
                        str(item["id"]) for item in meetings_list
                    }, "关键词没有同时命中通过真实入口导入的两场会议。"
                    validate_search_ui(page, base_url, args.query, initial_results)
                    filter_search_and_verify(page, base_url, args.query, meetings_list, initial_results)

                    target = initial_results[0]
                    validated_meetings: set[str] = set()
                    for result_index, result in enumerate(initial_results):
                        result_meeting_id = str(result["meeting_id"])
                        if result_meeting_id in validated_meetings:
                            continue
                        click_result_and_check_playback(page, result, result_index)
                        target = result
                        validated_meetings.add(result_meeting_id)
                    assert validated_meetings == {
                        str(item["id"]) for item in meetings_list
                    }, "并非每场会议都验证了搜索结果的定位跳转。"
                    target = rename_result_speaker_and_verify_display(
                        page, base_url, args.query, target
                    )
                    edit_result_and_verify_search(
                        page, base_url, args.query, target, initial_results
                    )
                    assert not browser_errors, (
                        f"浏览器出现 console.error 或 pageerror：{browser_errors}"
                    )
                    assert not http_errors, f"网页请求返回 HTTP 5xx：{http_errors}"
                finally:
                    context.close()
                    browser.close()
        finally:
            stop_app(app)
            if log_path.exists():
                log = log_path.read_text(encoding="utf-8", errors="replace")
                if "Traceback" in log:
                    raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    mode = "两场授权样例音频及配对转写" if args.fixtures else "两段真实录音转写"
    print(
        f"通过：{mode}、跨会议关键词命中、日期和会议筛选、关键词高亮、"
        "说话人显示、原声定位播放、编辑保存后搜索更新。"
    )


if __name__ == "__main__":
    run()
