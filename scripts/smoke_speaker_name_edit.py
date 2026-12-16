"""通过真实 Chromium 验证会议内发言人更名和字幕导出。

脚本只使用预置转写与本地 WAV 夹具，不调用语音识别模型，也不下载浏览器。
截图、实际下载的 SRT 和 JSON 验证报告保存在 $TMPDIR/speaker-name-edit-smoke。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
import wave
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

from meeting_transcript_studio.action_items.items import create_item
from meeting_transcript_studio.decision_log.decisions import create_decision

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
OLD_SPEAKER = "林然（产品）"
NEW_SPEAKER = "林然（市场）"
OTHER_SPEAKER = "周宁"
TARGET_SEGMENTS = [
    {
        "start": 1.25,
        "end": 3.5,
        "text": "确认新版本周五发布。",
        "speaker": OLD_SPEAKER,
    },
    {"start": 4.0, "end": 6.0, "text": "研发团队提交测试结果。", "speaker": OTHER_SPEAKER},
    {"start": 7.0, "end": 8.0, "text": "我负责准备发布公告。", "speaker": OLD_SPEAKER},
]
OTHER_MEETING_SEGMENTS = [
    {
        "start": 1.0,
        "end": 2.5,
        "text": "林然继续跟进产品验收。",
        "speaker": OLD_SPEAKER,
    },
    {"start": 3.0, "end": 4.0, "text": "周宁整理会议记录。", "speaker": OTHER_SPEAKER},
]


def seed_meeting(
    data_dir: Path,
    *,
    meeting_name: str,
    segments: list[dict[str, object]],
    speakers: list[str],
    audio_duration: float,
) -> str:
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{meeting_id}.wav"
    shutil.copyfile(RECORDING, meeting_dir / audio_name)
    record = {
        "segments": segments,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": speakers,
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": audio_duration,
        "meeting_name": meeting_name,
        "meeting_date": "2026-12-14",
        "minutes_summary": "",
    }
    transcript_path = meeting_dir / "transcript.json"
    transcript_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return meeting_id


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
        f"选择会议失败：{result}"
    )
    page.reload(wait_until="networkidle")


def current_transcript(page: Page) -> dict[str, object]:
    result = page.evaluate(
        """async () => {
          const response = await fetch('/api/transcript');
          if (!response.ok) throw new Error(`读取转写失败：HTTP ${response.status}`);
          return response.json();
        }"""
    )
    return result


def assert_segment_text_and_times_unchanged(
    before: list[dict[str, object]], after: list[dict[str, object]]
) -> None:
    before_values = [(row.get("start"), row.get("end"), row.get("text")) for row in before]
    after_values = [(row.get("start"), row.get("end"), row.get("text")) for row in after]
    assert after_values == before_values, "更名改动了片段正文或时间戳。"


def speaker_stat(
    stats: list[dict[str, object]], name: str
) -> dict[str, object]:
    matches = [entry for entry in stats if entry.get("speaker") == name]
    assert len(matches) == 1, f"找不到唯一的发言统计：{name}"
    return matches[0]


def wait_for_speaker_names(page: Page, expected: list[str]) -> None:
    page.wait_for_function(
        "expected => JSON.stringify([...document.querySelectorAll('#speaker-summary .speaker-stat-name')].map(node => node.textContent.trim())) === JSON.stringify(expected)",
        arg=expected,
        timeout=30_000,
    )


def verify_action_and_decision_files(
    action_items_path: Path,
    decisions_path: Path,
    action_items_before: bytes,
    decisions_before: bytes,
) -> None:
    action_items_after = action_items_path.read_bytes()
    decisions_after = decisions_path.read_bytes()
    assert action_items_after == action_items_before, "更名改动了行动项文件。"
    assert decisions_after == decisions_before, "更名改动了决策文件。"
    saved_action_items = json.loads(action_items_after)
    saved_decisions = json.loads(decisions_after)
    assert len(saved_action_items) == 1 and saved_action_items[0]["assignee"] == OLD_SPEAKER, (
        "行动项负责人没有保留原称呼。"
    )
    assert saved_decisions and all(
        row.get("speaker") == OLD_SPEAKER for row in saved_decisions
    ), "既有决策记录没有保留原发言人称呼。"


def expected_srt() -> str:
    return (
        "1\n"
        "00:00:01,250 --> 00:00:03,500\n"
        f"{NEW_SPEAKER}：确认新版本周五发布。\n\n"
        "2\n"
        "00:00:04,000 --> 00:00:06,000\n"
        f"{OTHER_SPEAKER}：研发团队提交测试结果。\n\n"
        "3\n"
        "00:00:07,000 --> 00:00:08,000\n"
        f"{NEW_SPEAKER}：我负责准备发布公告。\n"
    )


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到脱敏冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先在当前 Python 环境安装 browser-smoke 依赖。"
        ) from error

    output_dir = Path(os.environ.get("TMPDIR", tempfile.gettempdir())) / "speaker-name-edit-smoke"
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "report.json"
    srt_path = output_dir / "renamed-transcript.srt"

    with wave.open(str(RECORDING), "rb") as audio:
        audio_duration = audio.getnframes() / audio.getframerate()

    with tempfile.TemporaryDirectory(prefix="speaker-name-edit-data-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        target_meeting_id = seed_meeting(
            data_dir,
            meeting_name="发言人更名冒烟",
            segments=TARGET_SEGMENTS,
            speakers=[OLD_SPEAKER, OTHER_SPEAKER],
            audio_duration=audio_duration,
        )
        untouched_meeting_id = seed_meeting(
            data_dir,
            meeting_name="另一场会议更名隔离冒烟",
            segments=OTHER_MEETING_SEGMENTS,
            speakers=[OLD_SPEAKER, OTHER_SPEAKER],
            audio_duration=audio_duration,
        )

        target_dir = data_dir / "meetings" / target_meeting_id
        action_items_path = target_dir / "action_items.json"
        decisions_path = target_dir / "decisions.json"
        create_item(
            action_items_path,
            TARGET_SEGMENTS,
            0,
            assignee=OLD_SPEAKER,
            selected_text="确认新版本周五发布。",
            source_text="确认新版本周五发布。",
        )
        create_decision(
            decisions_path,
            TARGET_SEGMENTS,
            {
                "title": "周五发布新版本",
                "segment_index": 0,
                "source_text": "确认新版本周五发布。",
            },
        )
        action_items_before = action_items_path.read_bytes()
        decisions_before = decisions_path.read_bytes()

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temp_dir / "server.log"
        app = None
        browser_errors: list[str] = []
        report: dict[str, object] = {
            "status": "running",
            "target_meeting_id": target_meeting_id,
            "untouched_meeting_id": untouched_meeting_id,
            "rename": {"from": OLD_SPEAKER, "to": NEW_SPEAKER},
            "output_directory": str(output_dir),
            "screenshots": [],
            "checks": {},
        }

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
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")

                select_meeting(page, target_meeting_id)
                page.locator('#segment-list .segment[data-index="2"]').wait_for()
                before = current_transcript(page)
                segments_before = list(before["segments"])
                stats_before = list(before["speaker_stats"])
                assert segments_before == TARGET_SEGMENTS, "目标会议未载入预置转写。"
                assert speaker_stat(stats_before, OLD_SPEAKER)["count"] == 2
                screenshot_before = output_dir / "before-rename.png"
                page.screenshot(path=str(screenshot_before), full_page=True)
                report["screenshots"].append(str(screenshot_before))

                old_speaker_input = page.locator(
                    '#speaker-list input[data-original-speaker="林然（产品）"]'
                )
                assert old_speaker_input.count() == 1, "发言人编辑框没有载入原始姓名。"
                old_speaker_input.fill(NEW_SPEAKER)
                impact_message = page.locator("#speaker-rename-impact").inner_text()
                assert f"{OLD_SPEAKER} → {NEW_SPEAKER}（2 段）" in impact_message, (
                    f"保存前没有清楚显示本次影响的片段数量：{impact_message}"
                )
                assert "仅限当前会议" in impact_message, "更名提示没有说明只影响当前会议。"
                screenshot_preview = output_dir / "rename-preview.png"
                page.screenshot(path=str(screenshot_preview), full_page=True)
                report["screenshots"].append(str(screenshot_preview))
                page.locator("#apply-speaker-renames").click()
                page.wait_for_function(
                    "document.querySelector('#status').textContent.includes('已更新 1 位发言人的称呼，共同步 2 段转写。')",
                    timeout=30_000,
                )
                after = current_transcript(page)
                segments_after = list(after["segments"])
                stats_after = list(after["speaker_stats"])
                assert_segment_text_and_times_unchanged(segments_before, segments_after)
                assert [row["speaker"] for row in segments_after] == [
                    NEW_SPEAKER,
                    OTHER_SPEAKER,
                    NEW_SPEAKER,
                ], "更名没有只替换目标会议中的相应发言人。"
                new_stat = speaker_stat(stats_after, NEW_SPEAKER)
                old_stat = speaker_stat(stats_before, OLD_SPEAKER)
                assert new_stat["count"] == old_stat["count"] == 2
                assert new_stat["duration_seconds"] == old_stat["duration_seconds"]
                wait_for_speaker_names(page, [NEW_SPEAKER, OTHER_SPEAKER])

                screenshot_after = output_dir / "after-rename.png"
                page.screenshot(path=str(screenshot_after), full_page=True)
                report["screenshots"].append(str(screenshot_after))
                page.reload(wait_until="networkidle")
                persisted = current_transcript(page)
                assert persisted["segments"] == segments_after, "刷新后更名结果没有保存。"
                assert persisted["speaker_stats"] == stats_after, "刷新后发言统计没有保存。"
                wait_for_speaker_names(page, [NEW_SPEAKER, OTHER_SPEAKER])

                page.locator("#export-format").select_option("srt")
                with page.expect_download(timeout=30_000) as download_event:
                    page.locator(".export-button").click()
                download_event.value.save_as(srt_path)
                downloaded_srt = srt_path.read_text(encoding="utf-8")
                assert downloaded_srt == expected_srt(), (
                    "实际下载的 SRT 内容与更名后的转写不符。"
                )

                verify_action_and_decision_files(
                    action_items_path,
                    decisions_path,
                    action_items_before,
                    decisions_before,
                )

                select_meeting(page, untouched_meeting_id)
                page.locator('#segment-list .segment[data-index="1"]').wait_for()
                untouched = current_transcript(page)
                assert untouched["segments"] == OTHER_MEETING_SEGMENTS, (
                    "更名影响了另一场会议中同名的发言人。"
                )
                assert OLD_SPEAKER in untouched["speakers"] and NEW_SPEAKER not in untouched[
                    "speakers"
                ], "另一场会议中的发言人姓名没有保留。"
                screenshot_untouched = output_dir / "other-meeting-unchanged.png"
                page.screenshot(path=str(screenshot_untouched), full_page=True)
                report["screenshots"].append(str(screenshot_untouched))

                if browser_errors:
                    raise AssertionError(
                        "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                        + "\n".join(browser_errors)
                    )
                report["checks"] = {
                    "target_meeting_renamed": True,
                    "segment_text_and_timestamps_unchanged": True,
                    "speaker_stats_updated_and_persisted_after_reload": True,
                    "affected_segment_count_shown_before_and_after_save": 2,
                    "action_item_file_unchanged": True,
                    "action_item_assignee_preserved": OLD_SPEAKER,
                    "decision_file_unchanged": True,
                    "decision_speaker_preserved": OLD_SPEAKER,
                    "other_meeting_unchanged": True,
                    "downloaded_srt_contains_renamed_speaker": True,
                }
                report["speaker_stats_before"] = stats_before
                report["speaker_stats_after"] = stats_after
                report["srt_path"] = str(srt_path)
                report["srt_matches_expected"] = True
                report["browser_errors"] = browser_errors
                report["status"] = "passed"
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    report["server_log"] = log
                    if "Traceback" in log:
                        report["status"] = "failed"
                        report_path.write_text(
                            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("通过：会议内更名、刷新持久化、责任人原值及 SRT 导出均符合预期。")
    print(f"验证报告：{report_path}")


if __name__ == "__main__":
    run()
