"""在真实浏览器中验证连续片段 WAV 的导入、试听、下载与音频边界。

脚本通过正式音频上传流程导入临时生成的 WAV，并用临时 sitecustomize 固定转写结果，
因此不会下载或运行 ASR 模型。截图、下载文件、ffprobe 信息和核验报告保存在 TMPDIR。
"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from datetime import datetime, timezone
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 16_000
SOURCE_DURATION = 10.0
EXPECTED_START = 2.0
EXPECTED_END = 6.8
EXPECTED_SEGMENTS = [
    {"start": 2.0, "end": 2.8, "text": "确认本周发布计划。", "speaker": "甲"},
    {"start": 4.0, "end": 4.8, "text": "研发团队完成测试。", "speaker": "乙"},
    {"start": 6.0, "end": 6.8, "text": "下周同步最终结果。", "speaker": "丙"},
]
SEGMENT_FREQUENCIES = [220, 220, 440, 440, 660, 660, 880, 880, 1100, 1100]
TRANSCRIPT_BODY_FIELDS = ("start", "end", "text", "speaker")


def create_recording(path: Path) -> None:
    samples = array.array("h")
    for sample_index in range(int(SOURCE_DURATION * SAMPLE_RATE)):
        second = sample_index // SAMPLE_RATE
        phase = 2.0 * math.pi * SEGMENT_FREQUENCIES[second] * sample_index / SAMPLE_RATE
        samples.append(round(11_000 * math.sin(phase)))
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(samples.tobytes())


def create_transcription_injection(directory: Path, marker: Path) -> None:
    source = f'''import json
import os
from pathlib import Path

import meeting_transcript_studio.transcription as _transcription


def _smoke_transcribe_audio(audio_path):
    marker = os.environ["MTS_SMOKE_TRANSCRIPTION_MARKER"]
    with open(marker, "w", encoding="utf-8") as output:
        json.dump({{"uploaded_audio": Path(audio_path).name, "segments": 3}}, output)
    return {EXPECTED_SEGMENTS!r}

_transcription.transcribe_audio = _smoke_transcribe_audio
'''
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "sitecustomize.py").write_text(source, encoding="utf-8")
    marker.unlink(missing_ok=True)


def create_subtitles(path: Path) -> None:
    path.write_text(
        """WEBVTT

00:00:00.000 --> 00:00:01.000
这是一个没有源录音的字幕会议。

00:00:01.200 --> 00:00:02.000
应显示无法试听与下载的提示。
""",
        encoding="utf-8",
    )


def pcm_samples(path: Path) -> tuple[int, int, array.array[int]]:
    with wave.open(str(path), "rb") as audio:
        channels = audio.getnchannels()
        sample_width = audio.getsampwidth()
        sample_rate = audio.getframerate()
        if sample_width != 2:
            raise AssertionError(f"期望 16 位 PCM WAV，实际 sample_width={sample_width}")
        raw = audio.readframes(audio.getnframes())
    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()
    if channels != 1:
        raise AssertionError(f"期望单声道 WAV，实际 channels={channels}")
    return sample_rate, channels, samples


def correlation(left: array.array[int], right: array.array[int]) -> float:
    count = min(len(left), len(right))
    if count < 2:
        return 0.0
    left_values = left[:count]
    right_values = right[:count]
    left_mean = sum(left_values) / count
    right_mean = sum(right_values) / count
    covariance = sum(
        (left_value - left_mean) * (right_value - right_mean)
        for left_value, right_value in zip(left_values, right_values)
    )
    left_variance = sum((value - left_mean) ** 2 for value in left_values)
    right_variance = sum((value - right_mean) ** 2 for value in right_values)
    denominator = math.sqrt(left_variance * right_variance)
    return covariance / denominator if denominator else 0.0


def estimated_frequency(samples: array.array[int], sample_rate: int) -> float:
    crossings = sum(
        (left <= 0 < right) or (left >= 0 > right)
        for left, right in pairwise(samples)
    )
    duration = len(samples) / sample_rate
    return crossings / (2 * duration) if duration else 0.0


def content_hash(value: object) -> str:
    serialized = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def transcript_body(segments: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        {field: segment.get(field) for field in TRANSCRIPT_BODY_FIELDS}
        for segment in segments
    ]


def chapter_bookmarks(markers: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        {"id": marker["id"], "title": marker["title"], "time": float(marker["time"])}
        for marker in markers
    ]


def browser_json(page: Page, path: str) -> dict[str, object]:
    result = page.evaluate(
        """async (path) => {
          const response = await fetch(path);
          return { status: response.status, body: await response.json() };
        }""",
        path,
    )
    if result["status"] != 200:
        raise AssertionError(f"读取会议接口失败：{path}，HTTP {result['status']}")
    return result["body"]


def add_existing_chapter_bookmark(page: Page) -> list[dict[str, object]]:
    result = page.evaluate(
        """async () => {
          const response = await fetch('/api/chapter-markers', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: '导出前已有章节书签', time: 4.0 }),
          });
          return { status: response.status, body: await response.json() };
        }"""
    )
    if result["status"] != 201:
        raise AssertionError(f"创建已有章节书签失败：HTTP {result['status']}")
    return result["body"]["markers"]


def capture_meeting_state(
    page: Page,
    transcript_path: Path,
    source_audio_path: Path,
    uploaded_audio_hash: str,
    expected_segments: list[dict[str, object]],
    expected_markers: list[dict[str, object]],
) -> dict[str, object]:
    api_transcript = browser_json(page, "/api/transcript")
    api_markers = browser_json(page, "/api/chapter-markers")
    record = json.loads(transcript_path.read_text(encoding="utf-8"))
    source_audio_hash = file_hash(source_audio_path)
    api_body = transcript_body(api_transcript["segments"])
    disk_body = transcript_body(record["segments"])
    expected_body = transcript_body(expected_segments)
    api_bookmarks = chapter_bookmarks(api_markers["markers"])
    disk_bookmarks = chapter_bookmarks(record["chapter_markers"])
    expected_bookmarks = chapter_bookmarks(expected_markers)
    checks = {
        "transcript_body_matches_imported_segments": api_body == expected_body,
        "transcript_body_matches_disk": disk_body == api_body,
        "chapter_bookmarks_match_expected": api_bookmarks == expected_bookmarks,
        "chapter_bookmarks_match_disk": disk_bookmarks == api_bookmarks,
        "source_audio_matches_uploaded_recording": source_audio_hash == uploaded_audio_hash,
        "source_audio_reference_matches_file": record["audio_source"]
        == source_audio_path.name,
    }
    failed_checks = [name for name, passed in checks.items() if not passed]
    if failed_checks:
        raise AssertionError(f"导出前会议状态不符合预期：{failed_checks}")
    return {
        "segments": api_body,
        "markers": api_bookmarks,
        "source_audio_reference": record["audio_source"],
        "source_audio_sha256": source_audio_hash,
        "transcript_body_sha256": content_hash(api_body),
        "chapter_bookmarks_sha256": content_hash(api_bookmarks),
        "checks": checks,
    }


def verify_preserved_meeting_state(
    page: Page,
    transcript_path: Path,
    source_audio_path: Path,
    baseline: dict[str, object],
) -> dict[str, object]:
    api_transcript = browser_json(page, "/api/transcript")
    api_markers = browser_json(page, "/api/chapter-markers")
    record = json.loads(transcript_path.read_text(encoding="utf-8"))
    api_body = transcript_body(api_transcript["segments"])
    current_body = transcript_body(record["segments"])
    api_bookmarks = chapter_bookmarks(api_markers["markers"])
    current_bookmarks = chapter_bookmarks(record["chapter_markers"])
    current_audio_hash = file_hash(source_audio_path)
    expected_segments = baseline["segments"]
    expected_markers = baseline["markers"]
    expected_audio_hash = baseline["source_audio_sha256"]

    checks = {
        "transcript_body_unchanged_in_api": api_body == expected_segments,
        "transcript_body_unchanged_on_disk": current_body == expected_segments,
        "chapter_bookmarks_unchanged_in_api": api_bookmarks == expected_markers,
        "chapter_bookmarks_unchanged_on_disk": current_bookmarks == expected_markers,
        "source_audio_sha256_unchanged": current_audio_hash == expected_audio_hash,
        "source_audio_reference_unchanged": record["audio_source"]
        == baseline["source_audio_reference"],
    }
    failed_checks = [name for name, passed in checks.items() if not passed]
    if failed_checks:
        raise AssertionError(f"导出改写了原会议内容：{failed_checks}")
    return {
        "checks": checks,
        "transcript_body": {
            "comparison_fields": list(TRANSCRIPT_BODY_FIELDS),
            "segment_count": len(current_body),
            "sha256_before": baseline["transcript_body_sha256"],
            "sha256_after_api": content_hash(api_body),
            "sha256_after_disk": content_hash(current_body),
        },
        "chapter_bookmarks": {
            "count": len(current_bookmarks),
            "before": expected_markers,
            "after_api": api_bookmarks,
            "after_disk": current_bookmarks,
            "sha256_before": baseline["chapter_bookmarks_sha256"],
            "sha256_after_api": content_hash(api_bookmarks),
            "sha256_after_disk": content_hash(current_bookmarks),
        },
        "source_audio": {
            "path": source_audio_path.name,
            "sha256_before": expected_audio_hash,
            "sha256_after": current_audio_hash,
        },
    }


def save_audio_boundary_report(
    source_path: Path, excerpt_path: Path, ffprobe_output: str, report_path: Path
) -> dict[str, object]:
    source_rate, _, source_samples = pcm_samples(source_path)
    excerpt_rate, _, excerpt_samples = pcm_samples(excerpt_path)
    ffprobe = json.loads(ffprobe_output)
    source_start_frame = round(EXPECTED_START * source_rate)
    expected_end_frame = round(EXPECTED_END * source_rate)
    expected_samples = source_samples[source_start_frame:expected_end_frame]
    duration = len(excerpt_samples) / excerpt_rate
    window_size = round(0.3 * excerpt_rate)

    first_actual = excerpt_samples[:window_size]
    first_expected = expected_samples[:window_size]
    last_actual = excerpt_samples[-window_size:]
    last_expected = expected_samples[-window_size:]
    first_correlation = correlation(first_actual, first_expected)
    last_correlation = correlation(last_actual, last_expected)
    first_frequency = estimated_frequency(first_actual, excerpt_rate)
    last_frequency = estimated_frequency(last_actual, excerpt_rate)
    format_duration = float(ffprobe["format"]["duration"])
    boundary_checks = {
        "expected_start_seconds": EXPECTED_START,
        "expected_end_seconds": EXPECTED_END,
        "expected_duration_seconds": EXPECTED_END - EXPECTED_START,
        "source_duration_seconds": len(source_samples) / source_rate,
        "actual_duration_seconds": duration,
        "ffprobe_duration_seconds": format_duration,
        "source_sample_count": len(source_samples),
        "expected_sample_count": len(expected_samples),
        "actual_sample_count": len(excerpt_samples),
        "excerpt_to_source_sample_ratio": len(excerpt_samples) / len(source_samples),
        "first_300ms": {
            "expected_source_position_seconds": EXPECTED_START,
            "expected_frequency_hz": 440,
            "measured_frequency_hz": first_frequency,
            "correlation_with_source": first_correlation,
        },
        "last_300ms": {
            "expected_source_position_seconds": EXPECTED_END - 0.3,
            "expected_frequency_hz": 880,
            "measured_frequency_hz": last_frequency,
            "correlation_with_source": last_correlation,
        },
        "checks": {
            "sample_rate_matches_source": excerpt_rate == source_rate,
            "sample_count_matches_selected_range": len(excerpt_samples)
            == len(expected_samples),
            "audio_samples_match_exact_source_slice": excerpt_samples == expected_samples,
            "excerpt_is_shorter_than_full_recording": 0 < len(excerpt_samples)
            < len(source_samples),
            "duration_matches_selected_range": abs(
                duration - (EXPECTED_END - EXPECTED_START)
            ) <= 1 / excerpt_rate,
            "ffprobe_duration_matches_selected_range": abs(
                format_duration - (EXPECTED_END - EXPECTED_START)
            ) <= 1 / excerpt_rate,
            "first_boundary_matches_source": first_correlation >= 0.9
            and abs(first_frequency - 440) <= 8,
            "last_boundary_matches_source": last_correlation >= 0.9
            and abs(last_frequency - 880) <= 8,
        },
        "audio_stream": ffprobe["streams"][0],
    }
    report = {
        "source_file": source_path.name,
        "excerpt_file": excerpt_path.relative_to(report_path.parent).as_posix(),
        "boundary_validation": boundary_checks,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return boundary_checks


def attach_browser_diagnostics(page: Page, errors: list[str]) -> None:
    page.on(
        "console",
        lambda message: errors.append(
            f"console.error: {message.text} ({message.location})"
        )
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


def upload_and_check(page: Page, path: Path, *, expect_audio: bool) -> dict[str, object]:
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and response.url.endswith("/api/transcribe"),
        timeout=30_000,
    ) as upload_event:
        page.locator("#file-input").set_input_files(path)
    response = upload_event.value
    if response.status != 200:
        raise AssertionError(f"正式导入接口失败：HTTP {response.status}，{response.text()}")
    result = response.json()
    if bool(result.get("audio_available")) is not expect_audio:
        raise AssertionError(
            f"源音频状态不符合预期：audio_available={result.get('audio_available')}"
        )
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('转写完成')",
        timeout=60_000,
    )
    return result


def run(evidence_dir: Path | None = None) -> Path:
    if shutil.which("ffprobe") is None:
        raise RuntimeError("需要可执行的 ffprobe 才能验证下载 WAV 的时长与音轨信息。")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke`，并配置 Chromium。"
        ) from error

    if evidence_dir is None:
        parent = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        evidence_dir = parent / f"meeting-audio-excerpt-smoke-{stamp}-{os.getpid()}"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir = evidence_dir.resolve()
    data_dir = evidence_dir / "meeting-data"
    injection_dir = evidence_dir / "transcription-injection"
    source_path = evidence_dir / "uploaded-tone-recording.wav"
    subtitles_path = evidence_dir / "subtitle-meeting-without-audio.vtt"
    marker_path = evidence_dir / "transcription-injection-used.json"
    downloads_dir = evidence_dir / "downloads"
    downloads_dir.mkdir(exist_ok=True)
    create_recording(source_path)
    create_subtitles(subtitles_path)
    create_transcription_injection(injection_dir, marker_path)

    environment = os.environ.copy()
    environment["MTS_DATA_DIR"] = str(data_dir)
    environment["MTS_SMOKE_TRANSCRIPTION_MARKER"] = str(marker_path)
    python_paths = [str(injection_dir), str(ROOT)]
    if environment.get("PYTHONPATH"):
        python_paths.append(environment["PYTHONPATH"])
    environment["PYTHONPATH"] = os.pathsep.join(python_paths)
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = evidence_dir / "server.log"
    run_log_path = evidence_dir / "run.log"
    run_log_path.write_text("会议音频片段烟测开始。\n", encoding="utf-8")

    def log_run(message: str) -> None:
        with run_log_path.open("a", encoding="utf-8") as output:
            output.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")

    browser_errors: list[str] = []
    app = None
    failure: BaseException | None = None

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, args=["--autoplay-policy=no-user-gesture-required"]
            )
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)
            attach_browser_diagnostics(page, browser_errors)
            app = start_app(port, environment, log_path)
            wait_for_server(app, base_url)
            page.goto(base_url, wait_until="networkidle")

            upload_result = upload_and_check(page, source_path, expect_audio=True)
            if upload_result.get("segments") != EXPECTED_SEGMENTS:
                raise AssertionError(f"导入结果片段与固定转写不符：{upload_result.get('segments')}")
            if not marker_path.is_file():
                raise AssertionError("未调用临时转写桩，无法确认浏览器通过正式音频导入流程。")
            if len(upload_result["segments"]) != 3:
                raise AssertionError("上传 WAV 后未得到预期的三段转写。")
            meeting_id = upload_result.get("meeting_id")
            if not isinstance(meeting_id, str) or not meeting_id:
                raise AssertionError("正式导入接口没有返回会议编号。")
            transcript_path = data_dir / "meetings" / meeting_id / "transcript.json"
            if not transcript_path.is_file():
                raise AssertionError(f"正式导入未建立会议记录：{transcript_path}")
            imported_record = json.loads(transcript_path.read_text(encoding="utf-8"))
            source_audio_name = imported_record.get("audio_source")
            if not isinstance(source_audio_name, str):
                raise TypeError("正式导入后会议没有有效的源录音引用。")
            source_audio_path = transcript_path.parent / source_audio_name
            if not source_audio_path.is_file():
                raise AssertionError(f"正式导入后找不到会议源录音：{source_audio_path}")
            log_run(f"正式音频导入成功：meeting_id={meeting_id}，3 段转录。")

            expected_markers = add_existing_chapter_bookmark(page)
            if len(expected_markers) != 1:
                raise AssertionError(f"导出前章节书签数量错误：{len(expected_markers)}")
            baseline = capture_meeting_state(
                page,
                transcript_path,
                source_audio_path,
                file_hash(source_path),
                EXPECTED_SEGMENTS,
                expected_markers,
            )
            log_run("已建立章节书签并记录转录正文、书签和原录音基线哈希。")

            page.wait_for_function(
                """() => {
                  const start = document.querySelector('#range-wav-start');
                  const end = document.querySelector('#range-wav-end');
                  return start && end && !start.disabled && !end.disabled
                    && start.options.length >= 3 && end.options.length >= 3;
                }""",
                timeout=30_000,
            )
            page.locator("#range-wav-start").select_option("0")
            page.locator("#range-wav-end").select_option("2")
            page.locator("#range-wav-before").fill("0")
            page.locator("#range-wav-after").fill("0")
            range_summary = page.locator("#range-wav-summary").inner_text()
            if (
                "预计截取 00:00:02.000–00:00:06.800" not in range_summary
                or "预计时长 4.8 秒" not in range_summary
            ):
                raise AssertionError(f"页面显示的选择范围或预计时长错误：{range_summary}")
            page.locator("#range-wav-panel").screenshot(
                path=str(evidence_dir / "range-wav-selected-range.png")
            )
            log_run(f"已选择连续区间：{EXPECTED_START:.3f}–{EXPECTED_END:.3f} 秒。")

            with page.expect_response(
                lambda response: response.request.method == "POST"
                and response.url.endswith("/api/audio-quote/range-wav"),
                timeout=60_000,
            ) as preview_response_event:
                page.locator("#preview-range-wav").click()
            preview_response = preview_response_event.value
            if preview_response.status != 200:
                raise AssertionError(
                    f"生成连续 WAV 失败：HTTP {preview_response.status}，"
                    f"{preview_response.text()}"
                )
            preview_content_type = preview_response.headers.get("content-type", "")
            if not preview_content_type.startswith("audio/wav"):
                raise AssertionError(f"预听响应不是 WAV：{preview_content_type}")
            page.wait_for_function(
                """() => {
                  const audio = document.querySelector('#range-wav-preview-audio');
                  return audio && !audio.hidden && audio.src && audio.readyState >= 1
                    && Number.isFinite(audio.duration);
                }""",
                timeout=30_000,
            )
            preview_duration = float(
                page.locator("#range-wav-preview-audio").evaluate("audio => audio.duration")
            )
            if abs(preview_duration - (EXPECTED_END - EXPECTED_START)) > 0.05:
                raise AssertionError(f"预听 WAV 时长错误：{preview_duration:.3f} 秒")
            log_run(f"试听 WAV 生成成功：时长 {preview_duration:.3f} 秒。")
            page.locator("#range-wav-preview-audio").evaluate("audio => audio.play()")
            page.wait_for_function(
                """() => {
                  const audio = document.querySelector('#range-wav-preview-audio');
                  return audio && !audio.paused && audio.currentTime > 0.15;
                }""",
                timeout=10_000,
            )
            page.locator("#range-wav-preview-audio").evaluate("audio => audio.pause()")
            page.locator("#range-wav-panel").screenshot(
                path=str(evidence_dir / "range-wav-preview-ready.png")
            )

            with page.expect_download(timeout=30_000) as download_event:
                page.locator("#download-range-wav").click()
            downloaded = download_event.value
            download_path = downloads_dir / "continuous-range.wav"
            downloaded.save_as(download_path)
            if not download_path.is_file() or download_path.stat().st_size <= 44:
                raise AssertionError("浏览器没有保存有效的连续 WAV 下载文件。")

            ffprobe_result = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_format",
                    "-show_streams",
                    "-of",
                    "json",
                    str(download_path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
            )
            (evidence_dir / "ffprobe.json").write_text(
                json.dumps(
                    {
                        **json.loads(ffprobe_result.stdout),
                        "format": {
                            **json.loads(ffprobe_result.stdout)["format"],
                            "filename": download_path.relative_to(evidence_dir).as_posix(),
                        },
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            sanitized_ffprobe = (evidence_dir / "ffprobe.json").read_text(encoding="utf-8")
            boundary_checks = save_audio_boundary_report(
                source_path,
                download_path,
                sanitized_ffprobe,
                evidence_dir / "audio-boundary-report.json",
            )
            failed_checks = [name for name, passed in boundary_checks["checks"].items() if not passed]
            if failed_checks:
                raise AssertionError(f"下载 WAV 音频边界核验失败：{failed_checks}")
            preservation = verify_preserved_meeting_state(
                page, transcript_path, source_audio_path, baseline
            )
            log_run("下载 WAV 与源录音选区逐样本一致；会议正文、章节书签和原录音均未改变。")

            no_audio_upload = upload_and_check(page, subtitles_path, expect_audio=False)
            if no_audio_upload.get("segments") is None:
                raise AssertionError("无音频字幕会议没有返回转写片段。")
            page.wait_for_function(
                """() => document.querySelector('#range-wav-status')?.textContent
                  .includes('当前会议没有可用的源音频')""",
                timeout=30_000,
            )
            no_audio_status = page.locator("#range-wav-status").inner_text().strip()
            expected_no_audio_status = "当前会议没有可用的源音频，不能试听或下载连续 WAV。"
            no_audio_controls = page.evaluate(
                """() => {
                  const download = document.querySelector('#download-range-wav');
                  const preview = document.querySelector('#preview-range-wav');
                  return {
                    download_hidden: download.hidden,
                    download_disabled: download.disabled,
                    preview_disabled: preview.disabled,
                  };
                }"""
            )
            no_audio_checks = {
                "status_is_explicit_chinese_message": no_audio_status
                == expected_no_audio_status,
                "download_button_hidden": no_audio_controls["download_hidden"],
                "download_button_disabled": no_audio_controls["download_disabled"],
                "preview_button_disabled": no_audio_controls["preview_disabled"],
                "no_false_download_success_message": "已下载当前连续 WAV。"
                not in no_audio_status,
            }
            failed_no_audio_checks = [
                name for name, passed in no_audio_checks.items() if not passed
            ]
            if failed_no_audio_checks:
                raise AssertionError(f"无源音频状态核验失败：{failed_no_audio_checks}")
            page.locator("#range-wav-panel").screenshot(
                path=str(evidence_dir / "range-wav-no-source-audio.png")
            )
            log_run("无源音频会议显示明确中文提示，试听/下载不可用且未报告下载成功。")

            if browser_errors:
                raise AssertionError(
                    "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                    + "\n".join(browser_errors)
                )
            (evidence_dir / "browser-errors.json").write_text(
                json.dumps(browser_errors, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            required_evidence = [
                log_path,
                run_log_path,
                evidence_dir / "range-wav-selected-range.png",
                evidence_dir / "range-wav-preview-ready.png",
                evidence_dir / "range-wav-no-source-audio.png",
                download_path,
                evidence_dir / "ffprobe.json",
                evidence_dir / "audio-boundary-report.json",
                evidence_dir / "browser-errors.json",
            ]
            missing_evidence = [str(path) for path in required_evidence if not path.is_file()]
            if missing_evidence:
                raise AssertionError(f"评审证据缺失：{missing_evidence}")
            (evidence_dir / "run-report.json").write_text(
                json.dumps(
                    {
                        "upload": {
                            "recording": source_path.name,
                            "audio_available": upload_result["audio_available"],
                            "transcript_segments": len(upload_result["segments"]),
                            "transcription_stub_used": marker_path.is_file(),
                            "meeting_id": meeting_id,
                        },
                        "preview": {
                            "content_type": preview_content_type,
                            "duration_seconds": preview_duration,
                        },
                        "selected_range_summary": range_summary,
                        "download": download_path.relative_to(evidence_dir).as_posix(),
                        "audio_boundary_checks": boundary_checks["checks"],
                        "meeting_preservation": preservation,
                        "no_audio_status": no_audio_status,
                        "no_audio_checks": no_audio_checks,
                        "evidence": {
                            "files": [
                                path.relative_to(evidence_dir).as_posix()
                                for path in required_evidence
                            ]
                        },
                        "browser_errors": browser_errors,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
    except BaseException as error:
        failure = error
        (evidence_dir / "browser-errors.json").write_text(
            json.dumps(browser_errors, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (evidence_dir / "failure.json").write_text(
            json.dumps(
                {"error_type": type(error).__name__, "error": str(error)},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        raise
    finally:
        cleanup_errors: list[str] = []
        if app is not None:
            try:
                if app.poll() is None:
                    stop_app(app)
            except (OSError, subprocess.SubprocessError) as error:
                cleanup_errors.append(f"web server: {type(error).__name__}: {error}")
        if cleanup_errors:
            (evidence_dir / "cleanup-errors.json").write_text(
                json.dumps(cleanup_errors, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        if log_path.exists():
            log = log_path.read_text(encoding="utf-8", errors="replace")
            if "Traceback" in log:
                log_failure = RuntimeError(f"服务日志包含异常，请检查 {log_path}")
                if failure is None:
                    (evidence_dir / "failure.json").write_text(
                        json.dumps(
                            {"error_type": type(log_failure).__name__, "error": str(log_failure)},
                            ensure_ascii=False,
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                    raise log_failure
        if cleanup_errors and failure is None:
            raise RuntimeError(
                "清理浏览器或服务时发生异常，请检查 "
                f"{evidence_dir / 'cleanup-errors.json'}"
            )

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
    print(f"通过：连续 WAV 浏览器冒烟完成；证据保存在 {evidence_dir}")


if __name__ == "__main__":
    main()
