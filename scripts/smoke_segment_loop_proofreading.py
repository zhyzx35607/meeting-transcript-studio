"""通过真实浏览器验证片段循环试听和文字校对持久化。

脚本先通过正式文件选择上传短 WAV 并运行真实 ASR，再通过转写保存接口安装固定
片段以保证循环边界可重复。播放、timeupdate 和校对保存均经真实工作台验证。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "short.wav"
EXPECTED_SEGMENTS = [
    {"start": 1.0, "end": 2.5, "text": "确认本周的发布计划。", "speaker": "甲方"},
    {"start": 3.0, "end": 4.5, "text": "研发团队已经完成测试。", "speaker": "乙方"},
    {"start": 5.0, "end": 6.5, "text": "下周同步最终结果。", "speaker": "甲方"},
]
REVISED_TEXT = "研发团队已完成全部测试，等待校对确认。"
TRANSCRIPT_FIELDS = ("start", "end", "text", "speaker")


def attach_browser_diagnostics(page: Page, errors: list[str]) -> None:
    page.on(
        "console",
        lambda message: errors.append(f"console.error: {message.text}")
        if message.type == "error"
        else None,
    )
    page.on("pageerror", lambda error: errors.append(f"pageerror: {error}"))
    page.on(
        "response",
        lambda response: errors.append(f"HTTP {response.status}: {response.url}")
        if response.status >= 500
        else None,
    )


def upload_recording(page: Page) -> dict[str, object]:
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and response.url.endswith("/api/transcribe"),
        timeout=900_000,
    ) as upload_event:
        page.locator("#file-input").set_input_files(RECORDING)
    response = upload_event.value
    if response.status != 200:
        raise AssertionError(f"正式音频导入失败：HTTP {response.status}，{response.text()}")
    result = response.json()
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('转写完成')",
        timeout=60_000,
    )
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=30_000,
    )
    if not result.get("audio_available"):
        raise AssertionError("正式音频导入未保留源录音。")
    if not isinstance(result.get("segments"), list) or not result["segments"]:
        raise AssertionError("正式音频导入没有生成 ASR 片段。")
    return result


def transcript_record(page: Page) -> dict[str, object]:
    response = page.request.get(f"{page.url.rstrip('/')}/api/transcript")
    if response.status != 200:
        raise AssertionError(f"读取转写接口失败：HTTP {response.status}")
    return response.json()


def install_segment_fixture(page: Page) -> None:
    payload = {"segments": EXPECTED_SEGMENTS, "speakers": ["甲方", "乙方"]}
    response = page.request.post(
        f"{page.url.rstrip('/')}/api/transcript/save",
        data=json.dumps(payload, ensure_ascii=False),
        headers={"Content-Type": "application/json"},
    )
    if response.status != 200:
        raise AssertionError(f"准备循环测试片段失败：HTTP {response.status}，{response.text()}")


def transcript_body(segments: list[dict[str, object]]) -> list[dict[str, object]]:
    return [{field: segment.get(field) for field in TRANSCRIPT_FIELDS} for segment in segments]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def log_progress(path: Path, message: str) -> None:
    with path.open("a", encoding="utf-8") as output:
        output.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")


def install_loop_monitor(page: Page, start: float, end: float) -> None:
    page.evaluate(
        """({ start, end }) => {
          const audio = document.querySelector('#audio-player');
          const monitor = {
            start, end, wraps: 0, timeupdateEvents: 0, previousTime: null, observed: []
          };
          window.__segmentLoopMonitor = monitor;
          audio.addEventListener('timeupdate', () => {
            const current = audio.currentTime;
            monitor.timeupdateEvents += 1;
            monitor.observed.push(current);
            if (monitor.previousTime !== null && monitor.previousTime >= monitor.end - 0.5
                && current <= monitor.start + 0.2) {
              monitor.wraps += 1;
            }
            monitor.previousTime = current;
          }, true);
        }""",
        {"start": start, "end": end},
    )


def verify_loop_playback(page: Page, evidence_dir: Path) -> dict[str, object]:
    loop_button = page.locator('#segment-list .segment[data-index="0"] [data-action="loop"]')
    install_loop_monitor(
        page,
        float(EXPECTED_SEGMENTS[0]["start"]),
        float(EXPECTED_SEGMENTS[0]["end"]),
    )
    loop_button.click()
    page.wait_for_function(
        "document.querySelector('#segment-loop-toggle').getAttribute('aria-pressed') === 'true'"
    )
    page.wait_for_function(
        """() => {
          const audio = document.querySelector('#audio-player');
          return !audio.paused && audio.currentTime >= 1.05 && audio.currentTime < 2.5;
        }""",
        timeout=10_000,
    )
    page.wait_for_function(
        "window.__segmentLoopMonitor.wraps >= 2",
        timeout=15_000,
    )
    monitor = page.evaluate(
        """() => ({
          wraps: window.__segmentLoopMonitor.wraps,
          timeupdate_events: window.__segmentLoopMonitor.timeupdateEvents,
          observed_times: window.__segmentLoopMonitor.observed,
          paused: document.querySelector('#audio-player').paused,
          loop_pressed: document.querySelector('#segment-loop-toggle').getAttribute('aria-pressed'),
        })"""
    )
    if monitor["wraps"] < 2 or monitor["timeupdate_events"] < 5 or monitor["paused"]:
        raise AssertionError(f"未观察到连续原生播放和两次循环回跳：{monitor}")
    page.screenshot(path=str(evidence_dir / "loop-playback.png"), full_page=True)
    return monitor


def run(evidence_dir: Path | None = None) -> Path:
    if shutil.which("ffprobe") is None:
        raise RuntimeError("需要 ffprobe 才能导入并解码音频文件。")
    if not RECORDING.is_file():
        raise RuntimeError(f"找不到烟测音频：{RECORDING}")
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke`，并配置 Chromium。"
        ) from error

    if evidence_dir is None:
        parent = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        evidence_dir = parent / f"segment-loop-proofreading-{stamp}-{os.getpid()}"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir = evidence_dir.resolve()
    data_dir = evidence_dir / "meeting-data"
    log_path = evidence_dir / "server.log"
    run_log_path = evidence_dir / "run.log"
    source_hash_before = sha256_file(RECORDING)
    invocation = shlex.join([sys.executable, *sys.argv])
    run_log_path.write_text(
        f"片段循环与校对烟测开始。\n执行命令：{invocation}\n", encoding="utf-8"
    )

    environment = os.environ.copy()
    environment["MTS_DATA_DIR"] = str(data_dir)
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    browser_errors: list[str] = []
    app = None
    browser = None
    page = None
    failure: BaseException | None = None

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, args=["--autoplay-policy=no-user-gesture-required"]
            )
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(30_000)
            attach_browser_diagnostics(page, browser_errors)
            app = start_app(port, environment, log_path)
            wait_for_server(app, base_url)
            page.goto(base_url, wait_until="networkidle")

            upload_result = upload_recording(page)
            asr_segments = upload_result["segments"]
            meeting_id = upload_result.get("meeting_id")
            if not isinstance(meeting_id, str) or not meeting_id:
                raise AssertionError("正式音频导入没有返回会议编号。")

            meeting_dir = data_dir / "meetings" / meeting_id
            transcript_path = meeting_dir / "transcript.json"
            if not transcript_path.is_file():
                raise AssertionError(f"未创建正式会议转写文件：{transcript_path}")
            disk_record = json.loads(transcript_path.read_text(encoding="utf-8"))
            audio_source_name = disk_record.get("audio_source")
            if not isinstance(audio_source_name, str) or not audio_source_name:
                raise AssertionError("会议记录未引用上传的源音频。")
            source_audio_path = meeting_dir / audio_source_name
            source_hash_after_upload = sha256_file(source_audio_path)
            if source_hash_after_upload != source_hash_before:
                raise AssertionError("正式上传保存的源音频与 fixture 内容不一致。")

            page.screenshot(path=str(evidence_dir / "uploaded-asr-transcript.png"), full_page=True)
            install_segment_fixture(page)
            page.reload(wait_until="networkidle")
            page.locator("#segment-list .segment").first.wait_for()
            initial_segments = transcript_record(page)["segments"]
            initial_body = transcript_body(initial_segments)
            expected_body = transcript_body(EXPECTED_SEGMENTS)
            disk_record = json.loads(transcript_path.read_text(encoding="utf-8"))
            if (
                initial_body != expected_body
                or transcript_body(disk_record["segments"]) != expected_body
            ):
                raise AssertionError("安装测试片段后，API 或磁盘转写与预期内容不符。")
            page.screenshot(path=str(evidence_dir / "uploaded-meeting.png"), full_page=True)
            log_progress(run_log_path, "真实 ASR 完成后，通过转写保存接口安装固定循环测试片段。")

            playback = verify_loop_playback(page, evidence_dir)
            log_progress(run_log_path, "观察到原生 timeupdate 驱动的两次以上片段循环回跳。")

            page.locator("#next-segment").click()
            page.wait_for_function(
                """() => {
                  const audio = document.querySelector('#audio-player');
                  const first = document.querySelector('#segment-list .segment[data-index="0"] [data-action="loop"]');
                  const second = document.querySelector('#segment-list .segment[data-index="1"] [data-action="loop"]');
                  return first.getAttribute('aria-pressed') === 'false'
                    && second.getAttribute('aria-pressed') === 'true'
                    && audio.currentTime >= 3.0 && audio.currentTime < 3.3
                    && !audio.paused;
                }""",
                timeout=10_000,
            )
            second_segment = EXPECTED_SEGMENTS[1]
            page.evaluate(
                """({ start, end }) => {
                  const monitor = window.__segmentLoopMonitor;
                  Object.assign(monitor, {
                    start, end, wraps: 0, timeupdateEvents: 0,
                    previousTime: null, observed: []
                  });
                }""",
                {"start": second_segment["start"], "end": second_segment["end"]},
            )
            page.wait_for_function(
                "window.__segmentLoopMonitor.wraps >= 1",
                timeout=10_000,
            )
            page.screenshot(path=str(evidence_dir / "next-segment-loop.png"), full_page=True)
            second_loop_observation = page.evaluate(
                """() => ({
                  wraps: window.__segmentLoopMonitor.wraps,
                  observed_times: window.__segmentLoopMonitor.observed,
                  status: document.querySelector('#segment-loop-status').textContent
                })"""
            )
            log_progress(run_log_path, "下一段边界已实际回跳，并继续由播放器播放。")

            player = page.locator("#audio-player")
            page.wait_for_function(
                "document.querySelector('#audio-player').currentTime > 3.15",
                timeout=10_000,
            )
            before_exit_time = float(player.evaluate("audio => audio.currentTime"))
            page.locator("#exit-segment-loop").click()
            page.wait_for_function(
                "document.querySelector('#segment-loop-toggle').getAttribute('aria-pressed') === 'false'"
            )
            page.wait_for_function(
                """({ time, end }) => {
                  const audio = document.querySelector('#audio-player');
                  return !audio.paused && audio.currentTime > time + 0.2
                    && audio.currentTime > end + 0.2;
                }""",
                arg={"time": before_exit_time, "end": second_segment["end"]},
                timeout=10_000,
            )
            after_exit_time = float(player.evaluate("audio => audio.currentTime"))
            page.screenshot(path=str(evidence_dir / "playback-after-exit.png"), full_page=True)
            log_progress(run_log_path, "退出循环后播放器保持播放且时间继续前进。")

            target_row = page.locator('#segment-list .segment[data-index="1"]')
            target_row.locator('[data-action="edit"]').click()
            editor = target_row.locator(".segment-editor")
            editor.fill(REVISED_TEXT)
            target_row.locator('[data-action="save-text"]').click()
            page.wait_for_function(
                "document.querySelector('#status').textContent.includes('段落文字已保存')",
                timeout=15_000,
            )
            saved_segments = transcript_record(page)["segments"]
            expected_saved = [dict(segment) for segment in EXPECTED_SEGMENTS]
            expected_saved[1]["text"] = REVISED_TEXT
            if transcript_body(saved_segments) != transcript_body(expected_saved):
                raise AssertionError("校对保存后，转写 API 内容不符合预期。")
            if transcript_body(json.loads(transcript_path.read_text(encoding="utf-8"))["segments"]) != transcript_body(expected_saved):
                raise AssertionError("校对保存后，磁盘转写内容不符合预期。")
            page.screenshot(path=str(evidence_dir / "proofreading-saved.png"), full_page=True)
            log_progress(run_log_path, "校对文本经界面保存，时间戳和说话人未改动。")

            page.reload(wait_until="networkidle")
            page.locator("#segment-list .segment").first.wait_for()
            page.wait_for_function(
                "document.querySelector('#audio-player').readyState >= 1",
                timeout=30_000,
            )
            page.wait_for_function(
                "document.querySelector('#segment-list .segment[data-index=\"1\"] .segment-text').textContent.includes('等待校对确认')",
                timeout=10_000,
            )
            reloaded_segments = transcript_record(page)["segments"]
            final_body = transcript_body(reloaded_segments)
            final_record = json.loads(transcript_path.read_text(encoding="utf-8"))
            final_disk_body = transcript_body(final_record["segments"])
            source_hash_after = sha256_file(source_audio_path)
            timestamp_speaker_before = [
                (segment["start"], segment["end"], segment.get("speaker"))
                for segment in initial_segments
            ]
            timestamp_speaker_after = [
                (segment["start"], segment["end"], segment.get("speaker"))
                for segment in reloaded_segments
            ]
            checks = {
                "audio_uploaded_through_file_input": upload_result.get("audio_available") is True,
                "real_asr_generated_segments": bool(asr_segments),
                "loop_test_segments_installed_via_save_api": initial_body == expected_body,
                "loop_wraps_at_least_twice": playback["wraps"] >= 2,
                "native_timeupdate_events_observed": playback["timeupdate_events"] >= 5,
                "next_segment_looped_at_its_own_boundary": second_loop_observation["wraps"] >= 1,
                "playback_continued_past_loop_boundary_after_exit": after_exit_time
                > float(second_segment["end"]),
                "proofreading_text_persisted_after_reload": final_body == transcript_body(expected_saved),
                "api_and_disk_transcript_match": final_body == final_disk_body,
                "timestamps_and_speakers_unchanged": timestamp_speaker_after == timestamp_speaker_before,
                "source_audio_sha256_unchanged": source_hash_after == source_hash_before,
            }
            failed_checks = [name for name, passed in checks.items() if not passed]
            if failed_checks:
                raise AssertionError(f"烟测核验失败：{failed_checks}")
            if browser_errors:
                raise AssertionError(
                    "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                    + "\n".join(browser_errors)
                )
            page.screenshot(path=str(evidence_dir / "proofreading-after-reload.png"), full_page=True)
            write_json(evidence_dir / "browser-errors.json", browser_errors)
            write_json(
                evidence_dir / "run-report.json",
                {
                    "recording": str(RECORDING),
                    "meeting_id": meeting_id,
                    "audio_source": str(source_audio_path),
                    "actual_asr_segments": asr_segments,
                    "playback_observations": playback,
                    "next_segment_playback_observations": second_loop_observation,
                    "playback_after_loop_exit_time": after_exit_time,
                    "transcript_before": initial_body,
                    "transcript_after_reload": final_body,
                    "source_audio_sha256": {
                        "before_upload": source_hash_before,
                        "after_upload": source_hash_after_upload,
                        "after_proofreading_reload": source_hash_after,
                    },
                    "checks": checks,
                    "evidence_files": [
                        "server.log",
                        "run.log",
                        "browser-errors.json",
                        "uploaded-asr-transcript.png",
                        "uploaded-meeting.png",
                        "loop-playback.png",
                        "next-segment-loop.png",
                        "playback-after-exit.png",
                        "proofreading-saved.png",
                        "proofreading-after-reload.png",
                    ],
                },
            )
            log_progress(run_log_path, "片段循环与校对烟测全部通过。")
    except BaseException as error:
        failure = error
        failure_details: dict[str, object] = {
            "error_type": type(error).__name__,
            "error": str(error),
        }
        if page is not None:
            try:
                page.screenshot(path=str(evidence_dir / "failure.png"), full_page=True)
            except PlaywrightError as screenshot_error:
                failure_details["screenshot_error"] = str(screenshot_error)
            try:
                failure_details["page_state"] = page.evaluate(
                    """() => ({
                      url: location.href,
                      status: document.querySelector('#status')?.textContent || '',
                      segment_count: document.querySelectorAll('#segment-list .segment').length,
                      player_ready_state: document.querySelector('#audio-player')?.readyState ?? null,
                      player_error: document.querySelector('#audio-player')?.error?.code ?? null
                    })"""
                )
            except PlaywrightError as page_state_error:
                failure_details["page_state_error"] = str(page_state_error)
        write_json(evidence_dir / "browser-errors.json", browser_errors)
        write_json(evidence_dir / "failure.json", failure_details)
        log_progress(run_log_path, f"烟测失败：{type(error).__name__}: {error}")
        raise
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception as error:
                if failure is None:
                    write_json(
                        evidence_dir / "failure.json",
                        {"error_type": type(error).__name__, "error": str(error)},
                    )
                    raise
        if app is not None:
            try:
                if app.poll() is None:
                    stop_app(app)
            except (OSError, subprocess.SubprocessError) as error:
                write_json(
                    evidence_dir / "cleanup-errors.json",
                    [f"web server: {type(error).__name__}: {error}"],
                )
                if failure is None:
                    raise
        if (
            failure is None
            and log_path.exists()
            and "Traceback" in log_path.read_text(encoding="utf-8", errors="replace")
        ):
            error = RuntimeError(f"服务日志包含异常，请检查 {log_path}")
            write_json(
                evidence_dir / "failure.json",
                {"error_type": type(error).__name__, "error": str(error)},
            )
            raise error

    return evidence_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        help="证据输出目录（默认在 TMPDIR 下创建持久化目录）",
    )
    arguments = parser.parse_args()
    evidence_dir = run(arguments.evidence_dir)
    print(f"通过：片段循环与校对冒烟完成；证据保存在 {evidence_dir}")


if __name__ == "__main__":
    main()
