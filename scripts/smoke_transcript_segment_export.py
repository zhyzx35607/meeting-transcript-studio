"""通过真实本地 ASR 和浏览器验证搜索命中片段的 Markdown/CSV 导出。

运行前安装 browser-smoke 依赖，并将 PLAYWRIGHT_BROWSERS_PATH 指向已有 Chromium。
数据和下载文件写入临时目录；模型缓存复用 MTS_MODEL_CACHE，未设置时使用临时目录。
首次运行可能需要下载 faster-whisper tiny.en 模型。
"""

from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

# Keep direct ``python scripts/...`` execution independent of the current
# working directory.  The helper module imports the local package as well.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from smoke_transcript_search import (
    SMOKE_AUDIO,
    start_app,
    stop_app,
    unused_port,
    wait_for_segments,
    wait_for_server,
)

if TYPE_CHECKING:
    from playwright.sync_api import Page


def export_timestamp(value: object) -> str:
    milliseconds = max(0, round(float(value) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}:{milliseconds:03}"


def download_export(page: Page, downloads: Path, format_name: str) -> Path:
    button_id = "export-search-markdown" if format_name == "markdown" else "export-search-csv"
    filename = "selected-segments.md" if format_name == "markdown" else "selected-segments.csv"
    with page.expect_download(timeout=30_000) as download_event:
        page.locator(f"#{button_id}").click()
    path = downloads / filename
    download_event.value.save_as(path)
    page.wait_for_function(
        "document.querySelector('#search-selection-status').textContent.includes('已导出')",
        timeout=30_000,
    )
    return path


def verify_markdown(path: Path, segment: dict[str, object]) -> None:
    start = export_timestamp(segment["start"])
    end = export_timestamp(segment["end"])
    speaker_value = segment.get("speaker")
    speaker = str(speaker_value).strip() if speaker_value is not None else ""
    expected_speaker = speaker or "未标注"
    expected = f"# 选中片段\n\n**{start}–{end}** {expected_speaker}：{segment['text']}\n"
    actual = path.read_text(encoding="utf-8")
    assert actual == expected, f"Markdown 内容与原转写不符：{actual!r} != {expected!r}"


def verify_csv(path: Path, segment: dict[str, object]) -> None:
    with path.open(encoding="utf-8", newline="") as export_file:
        rows = list(csv.DictReader(export_file))
    speaker_value = segment.get("speaker")
    speaker = str(speaker_value).strip() if speaker_value is not None else ""
    expected = {
        "start": export_timestamp(segment["start"]),
        "end": export_timestamp(segment["end"]),
        "speaker": speaker or "未标注",
        "text": str(segment["text"]),
    }
    assert rows == [expected], f"CSV 内容与原转写不符：{rows!r} != {[expected]!r}"


def transcript_record(page: Page) -> dict[str, object]:
    response = page.request.get(f"{page.url}/api/transcript")
    if not response.ok:
        raise AssertionError(f"读取转写失败：HTTP {response.status}")
    return response.json()


def search_results(
    page: Page, query: str, *, speaker_filter: str = "all"
) -> list[dict[str, object]]:
    payload: dict[str, object] = {"query": query}
    if speaker_filter == "unlabeled":
        payload["unlabeled"] = True
    elif speaker_filter.startswith("speaker:"):
        payload["speaker"] = speaker_filter.removeprefix("speaker:")
    response = page.request.post(
        f"{page.url}/api/search",
        data=json.dumps(payload),
        headers={"Content-Type": "application/json"},
    )
    if not response.ok:
        raise AssertionError(f"搜索转写失败：HTTP {response.status}")
    return list(response.json()["results"])


def choose_search_result(
    page: Page,
    query: str,
    results: list[dict[str, object]],
    result_index: int,
) -> dict[str, object]:
    assert 0 <= result_index < len(results), f"搜索不到实际转写的原话：{query}"
    page.locator("#search-input").fill(query)
    page.wait_for_function(
        "expected => document.querySelector('#search-count').textContent.trim() === `${expected} 处`",
        arg=len(results),
        timeout=30_000,
    )
    result_buttons = page.locator("#search-results button[data-result-index]")
    assert result_buttons.count() == len(results), f"搜索面板结果数与保存文本不符：{query}"

    expected = results[result_index]
    expected_start = float(expected["start"])
    player = page.locator("#audio-player")
    offset = player.evaluate(
        """(audio, target) => {
          audio.pause();
          const candidate = audio.duration * 0.5;
          const alternate = audio.duration * 0.8;
          const start = Math.abs(candidate - target) > 0.1 ? candidate : alternate;
          window.__smokeOffsetSeeked = false;
          audio.addEventListener('seeked', () => {
            window.__smokeOffsetSeeked = true;
          }, { once: true });
          audio.currentTime = start;
          return start;
        }""",
        expected_start,
    )
    page.wait_for_function(
        "offset => window.__smokeOffsetSeeked && Math.abs(document.querySelector('#audio-player').currentTime - offset) < 0.05",
        arg=offset,
    )
    player.evaluate(
        """audio => {
          window.__smokeSeekingTime = null;
          audio.addEventListener('seeking', () => {
            // Capture the target as the browser begins the real seek, before
            // playback advances the current time.
            window.__smokeSeekingTime = audio.currentTime;
          }, { once: true });
        }"""
    )
    result_buttons.nth(result_index).click()
    page.wait_for_function("window.__smokeSeekingTime !== null", timeout=10_000)
    seeked_time = float(page.evaluate("window.__smokeSeekingTime"))
    assert abs(seeked_time - expected_start) < 0.05, (
        f"点击搜索命中后播放器定位不正确：{seeked_time} != {expected_start}"
    )
    segment_index = int(expected["segment_index"])
    page.wait_for_function(
        """index => {
          const row = document.querySelector(`.segment[data-index="${index}"]`);
          if (!row) return false;
          const bounds = row.getBoundingClientRect();
          return bounds.top >= 0 && bounds.bottom <= window.innerHeight;
        }""",
        arg=segment_index,
        timeout=10_000,
    )
    page.wait_for_function(
        """target => {
          const audio = document.querySelector('#audio-player');
          return !audio.paused && audio.currentTime > target + 0.02;
        }""",
        arg=expected_start,
        timeout=10_000,
    )
    return expected


def run() -> None:
    if not SMOKE_AUDIO.is_file():
        raise FileNotFoundError(f"找不到真实转写冒烟录音：{SMOKE_AUDIO}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --locked --extra browser-smoke`；"
            "脚本会复用 PLAYWRIGHT_BROWSERS_PATH 中已有的 Chromium。"
        ) from error

    environment = os.environ.copy()
    environment["MTS_MODEL"] = "tiny.en"
    environment["MTS_LANGUAGE"] = "en"
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    started_at = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="transcript-segment-export-smoke-") as temporary:
        temp_dir = Path(temporary)
        environment["MTS_DATA_DIR"] = str(temp_dir / "meeting-data")
        environment.setdefault("MTS_MODEL_CACHE", str(temp_dir / "model-cache"))
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        log_path = temp_dir / "server.log"
        app = None
        browser_errors: list[str] = []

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
                lambda response: browser_errors.append(f"HTTP {response.status}: {response.url}")
                if response.status >= 500
                else None,
            )
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.locator("#file-input").set_input_files(SMOKE_AUDIO)
                wait_for_segments(page)

                initial = transcript_record(page)
                if not initial["segments"]:
                    raise AssertionError("真实 ASR 没有返回可导出的转写片段")
                target_index = 0
                speaker_name = "冒烟发言人"
                page.locator("#new-speaker-name").fill(speaker_name)
                page.locator("#add-speaker").click()
                page.locator(
                    f'.segment[data-index="{target_index}"] [data-field="speaker"]'
                ).select_option(label=speaker_name)
                page.wait_for_function(
                    """async ({ index, speaker }) => {
                      const response = await fetch('/api/transcript');
                      const record = await response.json();
                      return record.segments[index]?.speaker === speaker;
                    }""",
                    arg={"index": target_index, "speaker": speaker_name},
                    timeout=30_000,
                )

                before = transcript_record(page)
                segments = before["segments"]
                target_segment = segments[target_index]
                query = str(target_segment["text"]).strip()
                if not query:
                    raise AssertionError("真实 ASR 返回了空白转写片段")
                speaker_filter = f"speaker:{speaker_name}"
                page.locator("#speaker-filter").select_option(speaker_filter)
                page.wait_for_function(
                    """index => {
                      const rows = [...document.querySelectorAll('#segment-list .segment')];
                      const visible = rows.filter(row => !row.hidden);
                      return visible.length === 1 && visible[0].dataset.index === String(index);
                    }""",
                    arg=target_index,
                    timeout=30_000,
                )
                assert page.locator("#search-input").input_value() == ""
                assert page.locator("#segment-count").inner_text().strip() == (
                    f"1 / {len(segments)} 段"
                )
                results = search_results(page, query, speaker_filter=speaker_filter)
                result_index = next(
                    (
                        index
                        for index, result in enumerate(results)
                        if int(result["segment_index"]) == target_index
                    ),
                    None,
                )
                if result_index is None:
                    raise AssertionError(f"搜索不到真实转写原话：{query!r}")

                hit = choose_search_result(page, query, results, result_index)
                assert int(hit["segment_index"]) == target_index
                checkbox = page.locator(
                    f'#search-results input[data-segment-index="{target_index}"]'
                ).first
                checkbox.check()
                page.wait_for_function(
                    "document.querySelector('#search-selection-count').textContent.trim() === '已选择 1 段'",
                    timeout=10_000,
                )

                markdown_path = download_export(page, downloads, "markdown")
                csv_path = download_export(page, downloads, "csv")
                verify_markdown(markdown_path, target_segment)
                verify_csv(csv_path, target_segment)
                after = transcript_record(page)
                assert after == before, (
                    "导出选中片段改动了保存的转写记录：\n"
                    f"{json.dumps(before, ensure_ascii=False, sort_keys=True)}\n!=\n"
                    f"{json.dumps(after, ensure_ascii=False, sort_keys=True)}"
                )
                assert not browser_errors, f"浏览器出现错误：{browser_errors}"
            finally:
                if app is not None and app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    elapsed = time.monotonic() - started_at
    print(
        "通过：short.wav 经本地 faster-whisper tiny.en 转写；通过界面标注发言人，"
        "验证仅发言人筛选以及发言人与实际原文联合搜索并定位后，"
        "选中片段的 Markdown/CSV 时间戳、发言人和原文均与 API 记录一致，"
        f"且导出前后转写未变（{len(segments)} 段，耗时 {elapsed:.1f} 秒）。"
    )


if __name__ == "__main__":
    run()
