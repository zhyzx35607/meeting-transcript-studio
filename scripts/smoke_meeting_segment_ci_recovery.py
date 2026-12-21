"""用真实网页验证搜索及倒序、不连续选段的音频和文字导出，不运行语音识别。

预先安装项目与 Playwright，复用默认或 PLAYWRIGHT_BROWSERS_PATH 指定的浏览器缓存。
运行：python scripts/smoke_meeting_segment_ci_recovery.py
合成音频、人工配套字幕、下载文件及脱敏证据均保留在 TMPDIR 下。
"""

from __future__ import annotations

import array
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
import wave
from datetime import datetime, timezone
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BROWSER_CACHE = (
    Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", Path.home() / ".cache/ms-playwright"))
    .expanduser()
    .resolve()
)
MEETING_NAME = "会议摘录恢复验证（合成音频与人工字幕，非识别结果）"
SEGMENTS = [
    {"start": 1.0, "end": 2.0, "text": "发布计划：先完成样例甲。", "speaker": "甲"},
    {"start": 3.0, "end": 4.0, "text": "无关议题：本段不得出现在导出中。", "speaker": "乙"},
    {"start": 5.0, "end": 6.0, "text": "发布计划：最后核对样例丙。", "speaker": "丙"},
]
EXPECTED_NOTE = f"""# 会议音频摘录

- 原会议：{MEETING_NAME}

## 选段内容

### 1. 倒序选段丙
- 原始时间范围：00:00:05.000–00:00:06.000
- 实际截取边界：00:00:05.000–00:00:06.000
- [00:00:05.000–00:00:06.000] 丙：发布计划：最后核对样例丙。

### 2. 倒序选段甲
- 原始时间范围：00:00:01.000–00:00:02.000
- 实际截取边界：00:00:01.000–00:00:02.000
- [00:00:01.000–00:00:02.000] 甲：发布计划：先完成样例甲。
"""


def seed_sample(data_dir: Path) -> None:
    """生成已知时间和频率的音频，以及明确标注为人工配套的转写记录。"""
    data_dir.mkdir(parents=True)
    sample_rate = 16_000
    samples = array.array("h")
    for frame_index in range(7 * sample_rate):
        seconds = frame_index / sample_rate
        frequency = next(
            (
                tone
                for start, end, tone in ((1, 2, 220), (3, 4, 440), (5, 6, 880))
                if start <= seconds < end
            ),
            0,
        )
        samples.append(round(9_000 * math.sin(2 * math.pi * frequency * seconds)))
    if sys.byteorder != "little":
        samples.byteswap()
    audio_source = "audio-0123456789abcdef0123456789abcdef.wav"
    with wave.open(str(data_dir / audio_source), "wb") as audio:
        audio.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        audio.writeframes(samples.tobytes())
    record = {
        "segments": SEGMENTS,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": ["甲", "乙", "丙"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_source,
        "audio_duration": 7.0,
        "meeting_name": MEETING_NAME,
        "minutes_summary": "合成音频配套的人工样例字幕，不是语音识别输出。",
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def isolate_environment(evidence: Path) -> dict[str, str]:
    directories = {
        "TMPDIR": "temporary",
        "HOME": "home",
        "XDG_CACHE_HOME": "cache",
        "XDG_CONFIG_HOME": "config",
        "XDG_DATA_HOME": "data",
        "XDG_STATE_HOME": "state",
        "HF_HOME": "cache/huggingface",
        "MTS_MODEL_CACHE": "cache/models",
        "TORCH_HOME": "cache/torch",
        "UV_CACHE_DIR": "cache/uv",
        "PYTHONPYCACHEPREFIX": "cache/pycache",
    }
    for variable, relative in directories.items():
        directory = evidence / relative
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[variable] = str(directory)
    os.environ.update(
        MTS_DATA_DIR=str(evidence / "meeting-data"),
        PLAYWRIGHT_BROWSERS_PATH=str(BROWSER_CACHE),
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        PYTHONUNBUFFERED="1",
    )
    sys.pycache_prefix = os.environ["PYTHONPYCACHEPREFIX"]
    tempfile.tempdir = None
    return os.environ.copy()


def wait_for_server(process: subprocess.Popen, url: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("正式命令行服务提前退出，请查看服务日志。")
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待正式命令行服务启动超时。")


def verify_audio(audio_path: Path, evidence: Path, execution: list[str]) -> dict:
    """独立解码已下载的音频，以时长和过零频率检查倒序拼接结果。"""
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(audio_path),
    ]
    execution.append("独立探测下载文件：" + " ".join(command))
    probe = subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
    metadata = json.loads(probe.stdout)
    (evidence / "audio-probe.json").write_text(probe.stdout, encoding="utf-8")
    streams = [stream for stream in metadata["streams"] if stream["codec_type"] == "audio"]
    assert len(streams) == 1 and streams[0]["codec_name"] == "aac", "下载文件不是单音轨 AAC"
    duration = float(metadata["format"]["duration"])
    assert abs(duration - 2.0) <= 0.15, f"下载音频时长不符：{duration} 秒，预期 2 秒"
    decoded = evidence / "decoded-check.wav"
    command = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-i",
        str(audio_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(decoded),
    ]
    execution.append("独立解码下载文件：" + " ".join(command))
    subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
    with wave.open(str(decoded), "rb") as audio:
        sample_rate = audio.getframerate()
        decoded_duration = audio.getnframes() / sample_rate
        samples = array.array("h", audio.readframes(audio.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    assert abs(decoded_duration - 2.0) <= 0.15, "独立解码后的音频时长不符"
    frequencies = []
    for start, end, expected in ((0.2, 0.8, 880), (1.2, 1.8, 220)):
        window = samples[round(start * sample_rate) : round(end * sample_rate)]
        crossings = sum(left <= 0 < right for left, right in pairwise(window))
        frequency = crossings * sample_rate / len(window)
        rms = math.sqrt(sum(sample * sample for sample in window) / len(window))
        assert rms > 1_000, f"导出音频的 {start}–{end} 秒窗口接近静音"
        assert abs(frequency - expected) < 10, (
            f"导出音频顺序或内容不符：{start}–{end} 秒为 {frequency:.2f} Hz，预期 {expected} Hz"
        )
        frequencies.append({"start": start, "end": end, "frequency_hz": frequency, "rms": rms})
    return {
        "duration_seconds": duration,
        "decoded_seconds": decoded_duration,
        "windows": frequencies,
    }


def run() -> int:
    evidence = Path(tempfile.mkdtemp(prefix="meeting-segment-ci-recovery-")).resolve()
    downloads = evidence / "downloads"
    downloads.mkdir()
    environment = isolate_environment(evidence)
    execution = ["使用合成音频和人工配套字幕，不运行 ASR，不下载浏览器或模型。"]
    diagnostics = {"console": [], "page_errors": [], "responses": [], "request_failures": []}
    errors: list[str] = []
    report = {
        "status": "running",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "fixture": {
            "meeting_name": MEETING_NAME,
            "description": "7秒合成音频与人工配套字幕，非语音识别输出。",
            "asr_used": False,
            "source_segments": SEGMENTS,
            "source_frequencies_hz": [220, 440, 880],
        },
        "selected_indices": [2, 0],
        "expected_audio_seconds": 2.0,
        "expected_audio_frequencies_hz": [880, 220],
    }
    process = browser = context = page = playwright = log_file = None
    browser_errors = (OSError, RuntimeError)
    operation_errors = (
        AssertionError,
        ImportError,
        OSError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
    )
    checks_complete = False
    base_url = ""
    log_path = evidence / "server.log"

    def redact(text: str) -> str:
        for original, replacement in (
            (str(evidence), "[证据目录]"),
            (str(ROOT), "[项目目录]"),
            (base_url, "[本地服务]"),
            (str(Path(sys.executable).parent.parent), "[运行环境]"),
        ):
            if original:
                text = text.replace(original, replacement)
        return text

    try:
        executable = Path(sys.executable).with_name("meeting-transcript-studio")
        if not executable.is_file():
            raise RuntimeError("当前 Python 环境没有正式命令行入口，请先安装项目。")
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                raise RuntimeError(f"缺少 {tool}，请先安装 FFmpeg 及其探测工具。")
        if not BROWSER_CACHE.is_dir():
            raise RuntimeError("找不到既有 Playwright 浏览器缓存；此脚本不会下载安装。")
        seed_sample(evidence / "meeting-data")
        execution.append("已生成配套样例：1–2秒220Hz，3–4秒440Hz，5–6秒880Hz。")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{port}"
        command = [str(executable), "--host", "127.0.0.1", "--port", str(port)]
        execution.append("启动正式命令行服务：" + " ".join(command))
        log_file = log_path.open("wb")
        process = subprocess.Popen(
            command, cwd=ROOT, env=environment, stdout=log_file, stderr=subprocess.STDOUT
        )
        wait_for_server(process, base_url)
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright

        browser_errors += (PlaywrightError,)
        operation_errors += (PlaywrightError,)
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True, downloads_path=str(downloads))
        report["browser_version"] = browser.version
        context = browser.new_context(
            accept_downloads=True, viewport={"width": 1440, "height": 1100}
        )
        page = context.new_page()
        page.set_default_timeout(30_000)

        def console_message(message) -> None:
            diagnostics["console"].append({"type": message.type, "text": message.text})
            if message.type == "error":
                errors.append("浏览器控制台错误：" + message.text)

        def page_error(error) -> None:
            diagnostics["page_errors"].append(str(error))
            errors.append("网页运行异常：" + str(error))

        def response_received(response) -> None:
            diagnostics["responses"].append({"status": response.status, "url": response.url})
            if response.status >= 500:
                errors.append(f"服务端响应错误：HTTP {response.status} {response.url}")

        page.on("console", console_message)
        page.on("pageerror", page_error)
        page.on("response", response_received)
        page.on(
            "requestfailed",
            lambda request: diagnostics["request_failures"].append(
                {"url": request.url, "failure": request.failure}
            ),
        )
        page.goto(base_url, wait_until="networkidle")
        page.wait_for_function("document.querySelectorAll('#segment-list .segment').length === 3")
        page.wait_for_function("document.querySelector('#audio-player').readyState >= 1")
        page.locator("#search-input").fill("发布计划")
        page.wait_for_function("""() => {
            const rows = [...document.querySelectorAll('#segment-list .segment')];
            return JSON.stringify(rows.filter(row => !row.hidden).map(row =>
                Number(row.dataset.index))) === '[0,2]';
        }""")
        assert page.locator("#segment-count").inner_text().strip() == "2 / 3 段", "搜索段数不符"
        page.wait_for_function("document.querySelector('#search-count').textContent === '2 处'")
        assert page.locator("#search-count").inner_text().strip() == "2 处", "搜索命中数不符"
        for segment_index in (2, 0):
            page.locator(f'input[data-quote-select="{segment_index}"]').check()
        page.locator('input[data-quote-title="2"]').fill("倒序选段丙")
        page.locator('input[data-quote-title="0"]').fill("倒序选段甲")
        page.locator("#quote-before").fill("0")
        page.locator("#quote-after").fill("0")
        assert page.locator("#quote-selection-count").inner_text().strip() == (
            "已选择 2 段，按勾选顺序导出"
        ), "选段计数或顺序说明不符"
        page.screenshot(path=str(evidence / "search-and-selection.png"), full_page=True)
        execution.append("已搜索发布计划，并按第3段、第1段的顺序勾选不连续发言。")
        page.locator("#preview-quote").click()
        page.wait_for_function("""() => {
            const audio = document.querySelector('#quote-preview-audio');
            const button = document.querySelector('#download-quote');
            return !audio.hidden && audio.readyState >= 1 && !button.disabled;
        }""")
        with (
            page.expect_download(
                lambda download: download.suggested_filename.endswith(".m4a")
            ) as audio_event,
            page.expect_download(
                lambda download: download.suggested_filename.endswith(".md")
            ) as note_event,
        ):
            page.locator("#download-quote").click()
        audio_path = downloads / Path(audio_event.value.suggested_filename).name
        note_path = downloads / Path(note_event.value.suggested_filename).name
        audio_event.value.save_as(audio_path)
        note_event.value.save_as(note_path)
        report["audio_validation"] = verify_audio(audio_path, evidence, execution)
        note = note_path.read_text(encoding="utf-8")
        assert note == EXPECTED_NOTE, "Markdown 的会议名、文字、说话人、时间范围或倒序不符"
        report["markdown_validation"] = {"exact_match": True, "selected_sections": 2}
        report["downloads"] = [
            {"path": str(path.relative_to(evidence)), "bytes": path.stat().st_size}
            for path in (audio_path, note_path)
        ]
        page.screenshot(path=str(evidence / "download-complete.png"), full_page=True)
        assert process.poll() is None, "正式服务在验证期间意外退出"
        assert not list((evidence / "cache/models").iterdir()), "样例验证不应创建或下载 ASR 模型"
        execution.append(
            "下载音频独立探测及解码通过：先880Hz后220Hz，共2秒；Markdown逐字验证通过。"
        )
        checks_complete = True
    except operation_errors:
        errors.append(traceback.format_exc())
    finally:
        if not checks_complete and not errors:
            errors.append("验证未完成，脚本被中断或出现未捕获异常。")
        if errors and page is not None:
            try:
                page.screenshot(path=str(evidence / "failure.png"), full_page=True, timeout=5_000)
            except browser_errors as error:
                execution.append("失败截图未能保存：" + str(error))
        for resource in (context, browser):
            if resource is not None:
                try:
                    resource.close()
                except browser_errors as error:
                    errors.append("关闭浏览器资源失败：" + str(error))
        if playwright is not None:
            try:
                playwright.stop()
            except browser_errors as error:
                errors.append("停止浏览器驱动失败：" + str(error))
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            except ProcessLookupError:
                pass
        if log_file is not None:
            log_file.close()
        if log_path.exists():
            server_log = log_path.read_text(encoding="utf-8", errors="replace")
            if "Traceback" in server_log:
                errors.append("服务日志包含 Traceback，请查看脱敏后的 server.log。")
            log_path.write_text(redact(server_log), encoding="utf-8")
        probe_path = evidence / "audio-probe.json"
        if probe_path.exists():
            probe_path.write_text(redact(probe_path.read_text(encoding="utf-8")), encoding="utf-8")
        report.update(
            status="failed" if errors else "passed",
            completed_at=datetime.now(timezone.utc).isoformat(),
            errors=errors,
        )
        for filename, payload in (
            ("report.json", report),
            ("browser-diagnostics.json", diagnostics),
        ):
            (evidence / filename).write_text(
                redact(json.dumps(payload, ensure_ascii=False, indent=2)) + "\n", encoding="utf-8"
            )
        (evidence / "execution.log").write_text(
            redact("\n".join(execution + errors)) + "\n", encoding="utf-8"
        )
    print(
        "通过：真实浏览器搜索、倒序不连续选段、音频与 Markdown 下载及独立校验。"
        if not errors
        else "失败：请查看脱敏报告与日志。"
    )
    print(f"证据目录：{evidence}")
    if errors:
        print(redact("\n".join(errors)), file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(run())
