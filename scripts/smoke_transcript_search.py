"""在真实浏览器中验证搜索筛选、回听和发言人导出。

运行前安装开发依赖，并将 Playwright 指向已有 Chromium 缓存，例如：
    export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv sync --extra browser-smoke
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv run python scripts/smoke_transcript_search.py

默认使用本地 VTT 和 WAV fixture，不调用 ASR。传入 --asr 可运行完整的真实转写、
章节标记、搜索回听、批量修订和导出冒烟流程。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import TYPE_CHECKING

from meeting_transcript_studio.subtitle_import import parse_subtitles

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
RECORDING = ROOT / "tests" / "fixtures" / "search-and-correction.wav"
SMOKE_AUDIO = ROOT / "tests" / "fixtures" / "short.wav"
SMOKE_SUBTITLES = ROOT / "tests" / "fixtures" / "smoke-search-briefing.vtt"
SEARCH_PHRASE = "Orion will launch in April"
REPLACEMENT_PHRASE = "Aurora will launch in April"
SMOKE_QUERY = "发布计划"
SMOKE_SPEAKER = "甲方"


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(port: int, environment: dict[str, str], log_path: Path) -> subprocess.Popen[bytes]:
    command = [
        str(Path(sys.executable).with_name("meeting-transcript-studio")),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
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
            with urllib.request.urlopen(url, timeout=5) as response:
                response.read()
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时。")


def post_json(url: str, payload: dict[str, object]) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read())


def wait_for_segments(page: Page) -> None:
    page.wait_for_function(
        """document.querySelectorAll('#segment-list .segment').length > 0
          || document.querySelector('#status').classList.contains('error')""",
        timeout=900_000,
    )
    if not page.locator("#segment-list .segment").count():
        error = page.locator("#status").inner_text().strip()
        raise AssertionError(f"真实转写失败：{error or '网页未返回转写片段'}")
    page.wait_for_function(
        "document.querySelector('#audio-player').readyState >= 1",
        timeout=30_000,
    )


def transcript_record(base_url: str) -> dict[str, object]:
    with urllib.request.urlopen(f"{base_url}/api/transcript", timeout=10) as response:
        return json.loads(response.read())


def transcript_segments(base_url: str) -> list[dict[str, object]]:
    return transcript_record(base_url)["segments"]


def topic_chapters(base_url: str) -> list[dict[str, object]]:
    with urllib.request.urlopen(f"{base_url}/api/topic-chapters", timeout=10) as response:
        return json.loads(response.read())["chapters"]


def chapter_markers(base_url: str) -> list[dict[str, object]]:
    with urllib.request.urlopen(f"{base_url}/api/chapter-markers", timeout=10) as response:
        return json.loads(response.read())["markers"]


def wait_for_chapter_markers(
    base_url: str,
    expected: list[dict[str, object]],
    timeout: float = 10,
) -> list[dict[str, object]]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        actual = chapter_markers(base_url)
        if actual == expected:
            return actual
        time.sleep(0.1)
    raise AssertionError(f"会议章节未保存为预期状态：{chapter_markers(base_url)} != {expected}")


def timestamp(seconds: float) -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{milliseconds:03}"


def assert_timestamp_metadata_unchanged(
    before: list[dict[str, object]], after: list[dict[str, object]]
) -> None:
    metadata_before = [
        (segment["start"], segment["end"], segment.get("speaker")) for segment in before
    ]
    metadata_after = [
        (segment["start"], segment["end"], segment.get("speaker")) for segment in after
    ]
    assert metadata_after == metadata_before, "修订改动了片段时间或说话人信息"


def search_results(
    base_url: str, query: str, *, speaker_filter: str = "all"
) -> list[dict[str, object]]:
    payload: dict[str, object] = {"query": query}
    if speaker_filter == "unlabeled":
        payload["unlabeled"] = True
    elif speaker_filter.startswith("speaker:"):
        payload["speaker"] = speaker_filter.removeprefix("speaker:")
    response = post_json(f"{base_url}/api/search", payload)
    return list(response["results"])


def search_and_check_count(
    page: Page, base_url: str, query: str
) -> list[dict[str, object]]:
    page.locator("#search-input").fill(query)
    speaker_filter = page.locator("#speaker-filter").input_value()
    results = search_results(base_url, query, speaker_filter=speaker_filter)
    page.wait_for_function(
        "expected => document.querySelector('#search-count').textContent.trim() === `${expected} 处`",
        arg=len(results),
        timeout=30_000,
    )
    result_buttons = page.locator("#search-results button[data-result-index]")
    assert result_buttons.count() == len(results), f"搜索面板结果数与保存文本不符：{query}"
    return results


def choose_search_result(
    page: Page,
    base_url: str,
    query: str,
    result_index: int,
) -> dict[str, object]:
    results = search_and_check_count(page, base_url, query)
    assert 0 <= result_index < len(results), f"搜索不到实际转写的原话：{query}"
    expected = results[result_index]
    expected_start = float(expected["start"])
    player = page.locator("#audio-player")

    # Move away from the target first so even a hit at 0.0秒 emits a seek event.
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
          window.__smokeSeekedTime = null;
          audio.addEventListener('seeked', () => {
            window.__smokeSeekedTime = audio.currentTime;
          }, { once: true });
        }"""
    )
    page.locator("#search-results button[data-result-index]").nth(result_index).click()
    page.wait_for_function("window.__smokeSeekedTime !== null", timeout=10_000)
    seeked_time = float(page.evaluate("window.__smokeSeekedTime"))
    assert math.isclose(seeked_time, expected_start, abs_tol=0.05), (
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


def search_term_for_segment(
    base_url: str, segment_index: int, text: str
) -> tuple[str, int]:
    for term in re.findall(r"[A-Za-z]{3,}", text):
        results = search_results(base_url, term)
        for result_index, result in enumerate(results):
            if int(result["segment_index"]) == segment_index:
                return term, result_index
    raise AssertionError(f"片段 {segment_index} 中没有可搜索的关键词：{text}")


def verify_search_and_replacement(page: Page, base_url: str) -> list[dict[str, object]]:
    page.locator("#file-input").set_input_files(RECORDING)
    wait_for_segments(page)

    original = transcript_segments(base_url)
    recognized_text = " ".join(str(segment["text"]) for segment in original)
    assert SEARCH_PHRASE.casefold() in recognized_text.casefold(), (
        f"真实转写结果未包含搜索原话 {SEARCH_PHRASE!r}：{recognized_text}"
    )
    assert sum(str(segment["text"]).casefold().count("orion") for segment in original) == 2

    timed_targets: list[tuple[int, dict[str, object]]] = []
    for segment_index, segment in enumerate(original):
        if not any(float(item[1]["start"]) == float(segment["start"]) for item in timed_targets):
            timed_targets.append((segment_index, segment))
        if len(timed_targets) == 2:
            break
    assert len(timed_targets) == 2, "真实转写必须包含至少两个不同时间位置的片段"
    for segment_index, segment in timed_targets:
        term, result_index = search_term_for_segment(
            base_url, segment_index, str(segment["text"])
        )
        hit = choose_search_result(page, base_url, term, result_index)
        assert int(hit["segment_index"]) == segment_index

    page.locator("#replace-find").fill("Orion")
    page.locator("#replace-with").fill("Aurora")

    def preview_and_choose(*, verify_playback: bool) -> tuple[int, int, int]:
        page.locator("#preview-replacement").click()
        match_inputs = page.locator("#correction-preview input[data-match-id]")
        page.wait_for_function(
            "document.querySelectorAll('#correction-preview input[data-match-id]').length === 2",
            timeout=30_000,
        )
        assert match_inputs.count() == 2, "预览应显示两处 Orion 命中"
        rows = page.locator("#correction-preview .replacement-row")
        target_rows = [
            index
            for index in range(rows.count())
            if SEARCH_PHRASE.casefold() in rows.nth(index).inner_text().casefold()
        ]
        assert len(target_rows) == 1, "预览应定位到包含完整原话的那处 Orion"
        selected_index = target_rows[0]
        selected_row = rows.nth(selected_index)
        selected_text = selected_row.inner_text()
        assert SEARCH_PHRASE in selected_text
        assert REPLACEMENT_PHRASE in selected_text
        assert all(
            rows.nth(index).locator("input[data-match-id]").is_checked()
            for index in range(rows.count())
        ), "新预览中的命中项应默认选中"

        match_id = selected_row.locator("input[data-match-id]").get_attribute("data-match-id")
        assert match_id is not None
        segment_index, match_start, match_end = map(int, match_id.split(":"))
        target_segment = original[segment_index]
        seek_button = selected_row.locator("button.replacement-seek")
        expected_start = float(target_segment["start"])
        assert math.isclose(
            float(seek_button.get_attribute("data-match-start")), expected_start, abs_tol=0.001
        ), "预览行的时间按钮没有指向命中片段"
        assert seek_button.inner_text() == timestamp(expected_start)

        other_index = next(index for index in range(rows.count()) if index != selected_index)
        rows.nth(other_index).locator("input[data-match-id]").uncheck()
        assert selected_row.locator("input[data-match-id]").is_checked()
        assert not rows.nth(other_index).locator("input[data-match-id]").is_checked()

        if verify_playback:
            player = page.locator("#audio-player")
            offset = player.evaluate(
                """(audio, target) => {
                  audio.pause();
                  const candidate = audio.duration * 0.5;
                  const alternate = audio.duration * 0.8;
                  const start = Math.abs(candidate - target) > 0.1 ? candidate : alternate;
                  audio.currentTime = start;
                  return start;
                }""",
                expected_start,
            )
            page.wait_for_function(
                "offset => Math.abs(document.querySelector('#audio-player').currentTime - offset) < 0.05",
                arg=offset,
                timeout=10_000,
            )
            player.evaluate(
                """audio => {
                  window.__smokeCorrectionSeekedTime = null;
                  audio.addEventListener('seeked', () => {
                    window.__smokeCorrectionSeekedTime = audio.currentTime;
                  }, { once: true });
                }"""
            )
            seek_button.click()
            page.wait_for_function(
                "window.__smokeCorrectionSeekedTime !== null", timeout=10_000
            )
            seeked_time = float(page.evaluate("window.__smokeCorrectionSeekedTime"))
            assert math.isclose(seeked_time, expected_start, abs_tol=0.05), (
                f"点击预览时间按钮后定位不正确：{seeked_time} != {expected_start}"
            )
            page.wait_for_function(
                """target => {
                  const audio = document.querySelector('#audio-player');
                  return !audio.paused && audio.currentTime > target + 0.02;
                }""",
                arg=expected_start,
                timeout=10_000,
            )
            player.evaluate("audio => audio.pause()")

        return segment_index, match_start, match_end

    selected_segment_index, selected_match_start, selected_match_end = preview_and_choose(
        verify_playback=True
    )
    expected_texts = [str(segment["text"]) for segment in original]
    selected_before = expected_texts[selected_segment_index]
    expected_texts[selected_segment_index] = (
        selected_before[:selected_match_start]
        + "Aurora"
        + selected_before[selected_match_end:]
    )
    page.locator("#apply-corrections").click()
    page.wait_for_function(
        "document.querySelector('#segment-list').innerText.includes('Aurora')"
        " && document.querySelector('#segment-list').innerText.includes('Orion')"
    )
    partially_corrected = transcript_segments(base_url)
    corrected_text = " ".join(str(segment["text"]) for segment in partially_corrected)
    assert corrected_text.casefold().count("aurora") == 1
    assert corrected_text.casefold().count("orion") == 1
    assert [str(segment["text"]) for segment in partially_corrected] == expected_texts, (
        "批量修订应只改变选中的一个命中，未选中的片段文字应保持原样"
    )
    assert_timestamp_metadata_unchanged(original, partially_corrected)
    assert search_and_check_count(page, base_url, "Orion")
    assert len(search_and_check_count(page, base_url, "Aurora")) == 1

    page.locator("#undo-correction").click()
    page.wait_for_function(
        "document.querySelector('#segment-list').innerText.includes('Orion')"
        " && !document.querySelector('#segment-list').innerText.includes('Aurora')"
    )
    restored = transcript_segments(base_url)
    restored_text = " ".join(str(segment["text"]) for segment in restored)
    assert restored_text.casefold().count("orion") == 2
    assert [str(segment["text"]) for segment in restored] == [
        str(segment["text"]) for segment in original
    ]
    assert_timestamp_metadata_unchanged(original, restored)

    preview_and_choose(verify_playback=False)
    page.locator("#apply-corrections").click()
    page.wait_for_function(
        "document.querySelector('#segment-list').innerText.includes('Aurora')"
        " && document.querySelector('#segment-list').innerText.includes('Orion')"
    )
    final_segments = transcript_segments(base_url)
    final_text = " ".join(str(segment["text"]) for segment in final_segments)
    assert final_text.casefold().count("aurora") == 1
    assert final_text.casefold().count("orion") == 1
    assert [str(segment["text"]) for segment in final_segments] == expected_texts
    assert_timestamp_metadata_unchanged(original, final_segments)

    assert search_and_check_count(page, base_url, "Orion")
    assert len(search_and_check_count(page, base_url, "Aurora")) == 1
    return original


def verify_topic_chapters(
    page: Page,
    base_url: str,
    segments: list[dict[str, object]],
) -> None:
    generated = topic_chapters(base_url)
    assert generated, "真实转写完成后没有生成议题章节"
    assert float(generated[0]["start"]) == float(segments[0]["start"])
    assert float(generated[-1]["end"]) == float(segments[-1]["end"])
    page.wait_for_function(
        "document.querySelectorAll('#topic-chapter-list .chapter-item').length > 0"
    )
    if len(generated) < 2:
        first_row = page.locator('#topic-chapter-list .chapter-item[data-chapter-index="0"]')
        first_row.locator('[data-chapter-action="split"]').click()
        page.wait_for_function(
            "document.querySelectorAll('#topic-chapter-list .chapter-item').length >= 2"
        )
        page.locator("#save-chapters").click()
        page.wait_for_function(
            "document.querySelector('#topic-chapter-status').textContent === '议题章节已保存。'"
        )
        generated = topic_chapters(base_url)
        assert len(generated) >= 2, "拆分并保存后仍不足两个议题章节"

    page.wait_for_function(
        "document.querySelectorAll('#topic-chapter-list .chapter-item').length > 0"
    )
    rows = page.locator("#topic-chapter-list .chapter-item")
    assert rows.count() == len(generated), "页面章节数量与真实转写生成结果不一致"

    first_chapter = generated[0]
    chapter_start = float(first_chapter["start"])
    chapter_end = float(first_chapter["end"])

    edited_title = "项目 Orion 发布计划"
    edited_start = round(chapter_start + 0.1, 1)
    edited_end = round(chapter_end - 0.1, 1)
    assert edited_start < edited_end, "章节时长太短，无法验证边界编辑和拆分"
    first_row = page.locator('#topic-chapter-list .chapter-item[data-chapter-index="0"]')
    first_row.locator('[data-chapter-field="title"]').fill(edited_title)
    start_input = first_row.locator('[data-chapter-field="start"]')
    start_input.fill(f"{edited_start:.1f}")
    start_input.press("Tab")
    end_input = page.locator(
        '#topic-chapter-list .chapter-item[data-chapter-index="0"] [data-chapter-field="end"]'
    )
    end_input.fill(f"{edited_end:.1f}")
    end_input.press("Tab")
    page.wait_for_function(
        "document.querySelector('#topic-chapter-status').textContent.includes('未保存')"
    )

    page.locator(
        '#topic-chapter-list .chapter-item[data-chapter-index="0"] [data-chapter-action="split"]'
    ).click()
    expected_count_after_split = len(generated) + 1
    page.wait_for_function(
        "count => document.querySelectorAll('#topic-chapter-list .chapter-item').length === count",
        arg=expected_count_after_split,
    )
    midpoint = round((edited_start + edited_end) / 2, 2)
    assert float(
        page.locator(
            '#topic-chapter-list .chapter-item[data-chapter-index="0"] [data-chapter-field="end"]'
        )
        .input_value()
    ) == midpoint
    assert float(
        page.locator(
            '#topic-chapter-list .chapter-item[data-chapter-index="1"] [data-chapter-field="start"]'
        )
        .input_value()
    ) == midpoint

    page.locator(
        '#topic-chapter-list .chapter-item[data-chapter-index="0"] [data-chapter-action="merge"]'
    ).click()
    page.wait_for_function(
        "count => document.querySelectorAll('#topic-chapter-list .chapter-item').length === count",
        arg=len(generated),
    )
    merged_title = f"{edited_title} / {edited_title}（续）"
    assert page.locator(
        '#topic-chapter-list .chapter-item[data-chapter-index="0"] [data-chapter-field="title"]'
    ).input_value() == merged_title

    page.locator(
        '#topic-chapter-list .chapter-item[data-chapter-index="0"] [data-chapter-action="split"]'
    ).click()
    page.wait_for_function(
        "count => document.querySelectorAll('#topic-chapter-list .chapter-item').length === count",
        arg=expected_count_after_split,
    )
    page.locator("#save-chapters").click()
    page.wait_for_function(
        "document.querySelector('#topic-chapter-status').textContent === '议题章节已保存。'"
    )

    saved = topic_chapters(base_url)
    assert len(saved) == expected_count_after_split, "保存后的议题章节数量不正确"
    assert saved[0] == {"title": merged_title, "start": edited_start, "end": midpoint}
    assert saved[1] == {
        "title": f"{merged_title}（续）",
        "start": midpoint,
        "end": edited_end,
    }
    assert saved[2:] == generated[1:], "拆分、合并意外改动了后续议题章节"

    page.reload(wait_until="networkidle")
    page.wait_for_function(
        """({ count, title }) => {
          const rows = document.querySelectorAll('#topic-chapter-list .chapter-item');
          return rows.length === count
            && rows[0]?.querySelector('[data-chapter-field="title"]')?.value === title
            && document.querySelector('#topic-chapter-status').textContent.includes('已载入');
        }""",
        arg={"count": expected_count_after_split, "title": merged_title},
        timeout=30_000,
    )
    restored = topic_chapters(base_url)
    assert restored == saved, "页面重载后没有恢复保存的议题章节标题和时间边界"

    rebuildable = [
        (
            index,
            chapter,
            round(math.ceil(float(chapter["start"]) * 10 - 1e-9) / 10, 1),
            round(math.floor(float(chapter["end"]) * 10 + 1e-9) / 10, 1),
        )
        for index, chapter in enumerate(saved)
    ]
    rebuildable = [item for item in rebuildable if item[2] < item[3]]
    assert rebuildable, "真实转写没有足够长的议题章节用于新增表单验证"
    deleted_index, deleted_chapter, recreated_start, recreated_end = max(
        rebuildable,
        key=lambda item: item[3] - item[2],
    )
    deleted_chapter = saved[deleted_index]
    page.locator(
        f'#topic-chapter-list .chapter-item[data-chapter-index="{deleted_index}"] '
        '[data-chapter-action="delete"]'
    ).click()
    page.wait_for_function(
        "count => document.querySelectorAll('#topic-chapter-list .chapter-item').length === count",
        arg=len(saved) - 1,
    )
    recreated_title = f"{deleted_chapter['title']}（重建）"
    page.locator("#new-topic-chapter-title").fill(recreated_title)
    page.locator("#new-topic-chapter-start").fill(f"{recreated_start:.1f}")
    page.locator("#new-topic-chapter-end").fill(f"{recreated_end:.1f}")
    page.locator("#add-topic-chapter").click()
    page.wait_for_function(
        "count => document.querySelectorAll('#topic-chapter-list .chapter-item').length === count",
        arg=len(saved),
    )
    page.locator("#save-chapters").click()
    page.wait_for_function(
        "document.querySelector('#topic-chapter-status').textContent === '议题章节已保存。'"
    )
    generated = topic_chapters(base_url)
    expected_after_rebuild = [dict(chapter) for chapter in saved]
    expected_after_rebuild[deleted_index] = {
        "title": recreated_title,
        "start": recreated_start,
        "end": recreated_end,
    }
    assert generated == expected_after_rebuild, "删除章节后使用新增表单重建，保存结果不正确"

    for index, chapter in enumerate(generated):
        chapter_start = float(chapter["start"])
        chapter_end = float(chapter["end"])
        chapter_row = page.locator(
            f'#topic-chapter-list .chapter-item[data-chapter-index="{index}"]'
        )
        matching_segments = [
            segment
            for segment in segments
            if float(segment["start"]) < chapter_end
            and float(segment["end"]) > chapter_start
            and str(segment["text"]).strip()
        ]
        transcript_excerpt = chapter_row.locator(".topic-chapter-transcript").inner_text()
        if matching_segments:
            assert f"对应 {len(matching_segments)} 段转写：" in transcript_excerpt
            assert str(matching_segments[0]["text"]).strip()[:30] in transcript_excerpt
        else:
            assert transcript_excerpt == "此时间范围内暂无匹配转写片段。"

        expected_segment_index = next(
            (
                segment_index
                for segment_index, segment in enumerate(segments)
                if float(segment["start"]) <= chapter_start < float(segment["end"])
            ),
            None,
        )
        if expected_segment_index is None:
            expected_segment_index = next(
                (
                    segment_index
                    for segment_index, segment in enumerate(segments)
                    if float(segment["start"]) >= chapter_start
                ),
                len(segments) - 1,
            )
        page.evaluate("window.scrollTo(0, 0)")
        chapter_row.locator('[data-chapter-action="seek"]').click()
        page.wait_for_function(
            """({ start }) => {
              const player = document.querySelector('#audio-player');
              return !player.paused && Math.abs(player.currentTime - start) < 0.4;
            }""",
            arg={"start": chapter_start},
            timeout=15_000,
        )
        page.wait_for_function(
            """({ index }) => {
              const row = document.querySelector(`#segment-list [data-index="${index}"]`);
              if (!row) return false;
              const rect = row.getBoundingClientRect();
              return rect.top >= 0 && rect.bottom <= window.innerHeight;
            }""",
            arg={"index": expected_segment_index},
            timeout=10_000,
        )
        transcript_row = page.locator(
            f'#segment-list [data-index="{expected_segment_index}"]'
        )
        assert str(segments[expected_segment_index]["text"]) in transcript_row.inner_text(), (
            f"第 {index + 1} 个议题章节没有定位到对应转写片段"
        )
        page.locator("#audio-player").evaluate("player => player.pause()")


def verify_manual_chapter_markers(
    page: Page,
    base_url: str,
    download_dir: Path,
) -> None:
    player = page.locator("#audio-player")
    current_segments = transcript_segments(base_url)
    duration = player.evaluate("player => player.duration")
    assert duration > 1, f"真实录音时长不足以验证章节跳转：{duration}"

    eligible_segments = [
        segment
        for segment in current_segments
        if float(segment["end"]) - float(segment["start"]) >= 0.6
    ]
    assert eligible_segments, "真实转写没有足够长的片段用于章节定位验证"
    target_index, target_segment = max(
        (
            (index, segment)
            for index, segment in enumerate(current_segments)
            if float(segment["end"]) - float(segment["start"]) >= 0.6
        ),
        key=lambda item: float(item[1]["end"]) - float(item[1]["start"]),
    )
    segment_start = float(target_segment["start"])
    segment_end = float(target_segment["end"])
    marker_time = round((segment_start + segment_end) / 2, 1)
    assert segment_start <= marker_time <= segment_end

    player.evaluate("(player, time) => { player.pause(); player.currentTime = time; }", marker_time)
    page.wait_for_function(
        "time => Math.abs(document.querySelector('#audio-player').currentTime - time) < 0.1",
        arg=marker_time,
        timeout=10_000,
    )
    page.locator("#new-chapter-title").fill("发布安排")
    page.locator("#add-chapter-marker").click()
    page.wait_for_function(
        "document.querySelectorAll('#chapter-list .chapter-item[data-marker-id]').length === 1"
    )
    marker = chapter_markers(base_url)[0]
    marker_id = str(marker["id"])
    assert marker["title"] == "发布安排"
    assert float(marker["time"]) == marker_time

    player.evaluate("player => { player.pause(); player.currentTime = 0; }")
    page.wait_for_function(
        "Math.abs(document.querySelector('#audio-player').currentTime) < 0.1",
        timeout=10_000,
    )
    page.locator("#new-chapter-title").fill("临时章节")
    page.locator("#add-chapter-marker").click()
    page.wait_for_function(
        "document.querySelectorAll('#chapter-list .chapter-item[data-marker-id]').length === 2"
    )
    markers = chapter_markers(base_url)
    assert {str(item["title"]) for item in markers} == {"发布安排", "临时章节"}
    temporary_marker = next(item for item in markers if item["title"] == "临时章节")
    temporary_marker_id = str(temporary_marker["id"])

    retained_row = page.locator(f'#chapter-list .chapter-item[data-marker-id="{marker_id}"]')
    retained_row.locator('[data-chapter-field="title"]').fill("产品发布时间表")
    retained_row.locator('[data-chapter-field="title"]').press("Tab")
    page.wait_for_function(
        """({ id, title }) => {
          const marker = document.querySelector(`#chapter-list [data-marker-id="${id}"]`);
          return marker?.querySelector('[data-chapter-field="title"]')?.value === title;
        }""",
        arg={"id": marker_id, "title": "产品发布时间表"},
    )
    wait_for_chapter_markers(
        base_url,
        [
            {"id": marker_id, "title": "产品发布时间表", "time": marker_time},
            {"id": temporary_marker_id, "title": "临时章节", "time": 0.0},
        ],
    )

    adjusted_time = round(marker_time + 0.1, 1)
    if adjusted_time > segment_end:
        adjusted_time = round(marker_time - 0.1, 1)
    assert adjusted_time != marker_time
    assert segment_start <= adjusted_time <= segment_end
    time_input = retained_row.locator('[data-chapter-field="time"]')
    time_input.fill(f"{adjusted_time:.1f}")
    time_input.press("Tab")
    page.wait_for_function(
        """({ id, time }) => {
          const row = document.querySelector(`#chapter-list [data-marker-id="${id}"]`);
          return Number(row?.querySelector('[data-chapter-field="time"]')?.value) === time;
        }""",
        arg={"id": marker_id, "time": adjusted_time},
    )
    wait_for_chapter_markers(
        base_url,
        [
            {"id": temporary_marker_id, "title": "临时章节", "time": 0.0},
            {"id": marker_id, "title": "产品发布时间表", "time": adjusted_time},
        ],
    )

    page.locator(
        f'#chapter-list .chapter-item[data-marker-id="{temporary_marker_id}"] '
        '[data-chapter-action="delete"]'
    ).click()
    page.wait_for_function(
        """({ id, title, time }) => {
          return document.querySelectorAll('#chapter-list .chapter-item[data-marker-id]').length === 1
            && document.querySelector('#chapter-list [data-marker-id] [data-chapter-field="title"]')?.value === title
            && Number(document.querySelector('#chapter-list [data-marker-id] [data-chapter-field="time"]')?.value) === time;
        }""",
        arg={"id": marker_id, "title": "产品发布时间表", "time": adjusted_time},
    )
    remaining_markers = wait_for_chapter_markers(
        base_url,
        [{"id": marker_id, "title": "产品发布时间表", "time": adjusted_time}],
    )

    page.reload(wait_until="networkidle")
    page.wait_for_function(
        """({ id, title, time }) => {
          const row = document.querySelector(`#chapter-list [data-marker-id="${id}"]`);
          return row?.querySelector('[data-chapter-field="title"]')?.value === title
            && Number(row?.querySelector('[data-chapter-field="time"]')?.value) === time;
        }""",
        arg={"id": marker_id, "title": "产品发布时间表", "time": adjusted_time},
        timeout=30_000,
    )
    restored_markers = chapter_markers(base_url)
    assert restored_markers == remaining_markers, "刷新后没有恢复会议章节标题和时间"

    page.locator(
        f'#chapter-list .chapter-item[data-marker-id="{marker_id}"] '
        '[data-chapter-action="seek"]'
    ).click()
    page.wait_for_function(
        """({ time, start, end, index }) => {
          const player = document.querySelector('#audio-player');
          const row = document.querySelector(`#segment-list .segment[data-index="${index}"]`);
          return !player.paused
            && Math.abs(player.currentTime - time) < 0.4
            && row?.classList.contains('is-playing')
            && start <= time && time <= end;
        }""",
        arg={
            "time": adjusted_time,
            "start": segment_start,
            "end": segment_end,
            "index": target_index,
        },
        timeout=15_000,
    )

    total_seconds = int(adjusted_time)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    expected_markdown = (
        "# 会议章节目录\n\n"
        f"- {hours:02}:{minutes:02}:{seconds:02} 产品发布时间表\n"
    )
    with page.expect_download(timeout=30_000) as download_event:
        page.locator("#export-chapters").click()
    download = download_event.value
    markdown_path = download_dir / "meeting-chapters.md"
    download.save_as(markdown_path)
    assert markdown_path.read_text(encoding="utf-8") == expected_markdown


def verify_speaker_labels_filter_replay_rename(page: Page, base_url: str) -> None:
    original = transcript_segments(base_url)
    assert len(original) >= 2, "真实转写至少需要两段，才能验证两位发言人"

    page.locator("#search-input").fill("")
    page.wait_for_function("document.querySelector('#search-count').textContent.trim() === ''")

    for name in ("甲方", "乙方"):
        page.locator("#new-speaker-name").fill(name)
        page.locator("#add-speaker").click()

    page.locator('.segment[data-index="0"] [data-field="speaker"]').select_option(label="甲方")
    page.locator('.segment[data-index="1"] [data-field="speaker"]').select_option(label="乙方")

    colors = {"甲方": "#1A73E8", "乙方": "#D93025"}
    for name, color in colors.items():
        page.locator(f'.speaker-name-row input[data-speaker-color="{name}"]').evaluate(
            """(input, value) => {
              input.value = value;
              input.dispatchEvent(new Event('input', { bubbles: true }));
              input.dispatchEvent(new Event('change', { bubbles: true }));
            }""",
            color,
        )

    page.wait_for_function(
        """async () => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.segments[0]?.speaker === '甲方'
            && record.segments[1]?.speaker === '乙方'
            && record.speaker_colors?.['甲方'] === '#1A73E8'
            && record.speaker_colors?.['乙方'] === '#D93025';
        }""",
        timeout=30_000,
    )

    for index, name in enumerate(("甲方", "乙方")):
        color = colors[name]
        row = page.locator(f'.segment[data-index="{index}"]')
        label = row.locator(".segment-speaker-label")
        assert row.get_attribute("data-speaker") == name
        assert row.evaluate("row => row.style.getPropertyValue('--speaker-color')") == color
        assert label.inner_text() == name

        page.locator("#audio-player").evaluate("player => player.pause()")
        page.locator(f'.segment[data-index="{index}"] .segment-time').click()
        page.wait_for_function(
            """({ speaker, text }) => {
              const player = document.querySelector('#audio-player');
              const location = document.querySelector('#playback-location');
              return !player.paused && !location.hidden
                && document.querySelector('#playback-speaker-name').textContent === speaker
                && document.querySelector('#playback-location-text').textContent === text;
            }""",
            arg={"speaker": name, "text": str(original[index]["text"])},
            timeout=15_000,
        )
        assert abs(
            page.locator("#audio-player").evaluate("player => player.currentTime")
            - float(original[index]["start"])
        ) < 1.0, f"{name}片段未从对应录音位置开始播放"
        assert page.locator("#playback-location").evaluate(
            "element => element.style.getPropertyValue('--speaker-color')"
        ) == color
        assert page.locator("#playback-speaker").evaluate(
            "element => element.style.getPropertyValue('--speaker-color')"
        ) == color
        label_background = label.evaluate("element => getComputedStyle(element).backgroundColor")
        speaker_dot_background = page.locator(".playback-speaker-dot").evaluate(
            "element => getComputedStyle(element).backgroundColor"
        )
        assert label_background == speaker_dot_background, f"{name}的片段标签与播放定位颜色不一致"
        location_border_color = page.locator("#playback-location").evaluate(
            "element => getComputedStyle(element).borderLeftColor"
        )
        assert location_border_color == speaker_dot_background, (
            f"{name}的播放定位边框与发言人颜色不一致"
        )

    page.locator("#speaker-filter").select_option(label="甲方")
    rows = page.locator("#segment-list .segment")
    assert rows.count() == len(original)
    assert rows.nth(0).is_visible(), "甲方筛选应保留已标注的片段"
    assert all(not rows.nth(index).is_visible() for index in range(1, rows.count())), (
        "甲方筛选仍显示其他发言人的片段"
    )
    assert page.locator("#segment-count").inner_text().strip() == f"1 / {len(original)} 段"

    expected_start = float(original[0]["start"])
    page.locator("#audio-player").evaluate(
        """player => {
          player.pause();
          window.__speakerReplayPlayEvents = 0;
          player.addEventListener('play', () => {
            window.__speakerReplayPlayEvents += 1;
          }, { once: true });
        }"""
    )
    assert page.locator("#audio-player").evaluate("player => player.paused")
    page.locator('.segment[data-index="0"] .segment-time').click()
    page.wait_for_function(
        """() => {
          const player = document.querySelector('#audio-player');
          return window.__speakerReplayPlayEvents === 1 && !player.paused;
        }""",
        timeout=15_000,
    )
    actual_time = page.locator("#audio-player").evaluate("player => player.currentTime")
    assert abs(actual_time - expected_start) < 1.0, (
        f"筛选后的片段未从录音位置回听：{actual_time} != {expected_start}"
    )

    rename_row = page.locator(".speaker-name-row").filter(
        has=page.locator('input[aria-label="修改发言人姓名：甲方"]')
    )
    rename_row.locator("input").fill("李明")
    rename_row.get_by_role("button", name="改名").click()
    page.wait_for_function(
        """async () => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.segments[0]?.speaker === '李明'
            && !record.segments.some(segment => segment.speaker === '甲方')
            && record.speaker_colors?.['李明'] === '#1A73E8'
            && record.speaker_colors?.['乙方'] === '#D93025';
        }""",
        timeout=30_000,
    )
    assert page.locator("#speaker-filter").input_value() == "speaker:李明"
    assert rows.nth(0).is_visible(), "改名后原发言人筛选应更新为新姓名"
    assert all(not rows.nth(index).is_visible() for index in range(1, rows.count()))


def verify_exports(
    page: Page,
    base_url: str,
    download_dir: Path,
    *,
    expected_speakers: tuple[str, ...] = (),
    renamed_from: str | None = None,
) -> None:
    segments = transcript_segments(base_url)
    expected_times = [
        (timestamp(float(segment["start"])), timestamp(float(segment["end"])))
        for segment in segments
    ]

    for format_name in ("txt", "srt", "vtt"):
        page.locator("#export-format").select_option(format_name)
        with page.expect_download(timeout=30_000) as download_event:
            page.locator(".export-button").click()
        download = download_event.value
        path = download_dir / f"transcript.{format_name}"
        download.save_as(path)
        content = path.read_text(encoding="utf-8")
        assert "Aurora" in content and "Orion" in content
        assert content.casefold().count("aurora") == 1
        assert content.casefold().count("orion") == 1
        assert REPLACEMENT_PHRASE in content
        for speaker in expected_speakers:
            assert content.count(f"{speaker}：") == 1, (
                f"{format_name.upper()} 未正确导出发言人 {speaker}"
            )
        if renamed_from:
            assert f"{renamed_from}：" not in content

        if format_name == "txt":
            assert all(f"[{start.replace(',', ':')}]" in content for start, _ in expected_times)
        elif format_name == "srt":
            actual_times = re.findall(
                r"^(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})$",
                content,
                re.MULTILINE,
            )
            assert actual_times == expected_times, (
                f"SRT 时间戳与已保存片段不一致：{actual_times} != {expected_times}"
            )
        else:
            assert content.startswith("WEBVTT\n\n"), "VTT 文件缺少标准 WEBVTT 文件头"
            expected_vtt_times = [
                (start.replace(",", "."), end.replace(",", "."))
                for start, end in expected_times
            ]
            actual_vtt_times = re.findall(
                r"^(\d{2}:\d{2}:\d{2}\.\d{3}) --> (\d{2}:\d{2}:\d{2}\.\d{3})$",
                content,
                re.MULTILINE,
            )
            assert actual_vtt_times == expected_vtt_times, (
                f"VTT 时间戳与已保存片段不一致：{actual_vtt_times} != {expected_vtt_times}"
            )


def run_asr() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到原创冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke`，并将 "
            "`PLAYWRIGHT_BROWSERS_PATH` 指向已安装 Chromium 的缓存目录。"
        ) from error

    environment = os.environ.copy()
    environment["MTS_LANGUAGE"] = "en"
    environment["MTS_MODEL"] = environment.get("MTS_MODEL", "tiny.en")
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"

    with tempfile.TemporaryDirectory(prefix="transcript-search-smoke-") as temporary:
        temp_dir = Path(temporary)
        environment["MTS_DATA_DIR"] = str(temp_dir / "meeting-data")
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(30_000)

            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                original_segments = verify_search_and_replacement(page, base_url)
                verify_topic_chapters(page, base_url, original_segments)
                verify_manual_chapter_markers(page, base_url, downloads)
                verify_speaker_labels_filter_replay_rename(page, base_url)

                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.wait_for_function(
                    "document.querySelectorAll('#segment-list .segment').length > 0"
                )
                assert not page.locator("#undo-correction").is_disabled(), (
                    "重启恢复后应保留上次批量修正的撤销状态"
                )
                persisted_record = transcript_record(base_url)
                persisted = persisted_record["segments"]
                original_times = [
                    (segment["start"], segment["end"]) for segment in original_segments
                ]
                persisted_times = [
                    (segment["start"], segment["end"]) for segment in persisted
                ]
                assert persisted_times == original_times, "重启恢复后片段时间戳发生变化"
                assert persisted[0].get("speaker") == "李明"
                assert persisted[1].get("speaker") == "乙方"
                assert persisted_record["speaker_colors"] == {
                    "李明": "#1A73E8",
                    "乙方": "#D93025",
                }
                assert page.locator(
                    '.speaker-name-row input[data-speaker-color="李明"]'
                ).input_value().upper() == "#1A73E8"
                assert page.locator(
                    '.speaker-name-row input[data-speaker-color="乙方"]'
                ).input_value().upper() == "#D93025"
                assert page.locator('.segment[data-index="0"]').evaluate(
                    "row => row.style.getPropertyValue('--speaker-color')"
                ) == "#1A73E8"
                assert (
                    page.locator('.segment[data-index="0"] .segment-speaker-label').inner_text()
                    == "李明"
                )
                persisted_text = " ".join(str(segment["text"]) for segment in persisted)
                assert persisted_text.casefold().count("aurora") == 1
                assert persisted_text.casefold().count("orion") == 1

                assert len(search_and_check_count(page, base_url, "Orion")) == 1, (
                    "重启后未选中的 Orion 命中没有保留"
                )
                assert len(search_and_check_count(page, base_url, REPLACEMENT_PHRASE)) == 1, (
                    "重启后修订后的转写与保存内容不一致"
                )
                verify_exports(
                    page,
                    base_url,
                    downloads,
                    expected_speakers=("李明", "乙方"),
                    renamed_from="甲方",
                )
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if app.poll() is not None and log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print(
        "通过：真实录音转写、议题章节生成/跳转/编辑/拆分/合并/保存与恢复、"
        "手动章节新增/重命名/调时/删除/刷新恢复/转写同步跳转/Markdown 下载、"
        "搜索定位、选择性修订、撤销、发言人标注与筛选回听、"
        "颜色保存与转写/播放定位一致、改名后颜色恢复、TXT/SRT/VTT 导出和重启恢复。"
    )


def seed_fixture_transcript(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    audio_name = f"audio-{uuid.uuid4().hex}.wav"
    shutil.copyfile(SMOKE_AUDIO, data_dir / audio_name)
    with wave.open(str(SMOKE_AUDIO), "rb") as audio:
        audio_duration = audio.getnframes() / audio.getframerate()
    segments = parse_subtitles(SMOKE_SUBTITLES.read_bytes(), "vtt")
    record = {
        "segments": segments,
        "chapter_markers": [],
        "topic_chapters": None,
        "topic_chapters_generated": False,
        "speakers": [SMOKE_SPEAKER, "乙方"],
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": audio_duration,
        "meeting_name": "搜索筛选冒烟",
        "minutes_summary": "",
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def verify_fixture_search_and_exports(
    page: Page, base_url: str, downloads: Path
) -> None:
    rows = page.locator("#segment-list .segment")
    page.wait_for_function(
        "document.querySelectorAll('#segment-list .segment').length === 2",
        timeout=30_000,
    )
    page.locator("#speaker-filter").select_option(f"speaker:{SMOKE_SPEAKER}")
    page.locator("#search-input").fill(SMOKE_QUERY)
    page.wait_for_function(
        """() => {
          const rows = [...document.querySelectorAll('#segment-list .segment')];
          return rows.length === 2 && rows.filter(row => !row.hidden).length === 1
            && rows[0].hidden === false && rows[1].hidden === true;
        }""",
        timeout=30_000,
    )
    assert page.locator("#segment-count").inner_text().strip() == "1 / 2 段"

    no_match_query = "不存在的搜索词"
    no_match_results = search_results(
        base_url, no_match_query, speaker_filter=f"speaker:{SMOKE_SPEAKER}"
    )
    assert not no_match_results, f"无匹配查询意外返回结果：{no_match_results}"
    page.locator("#search-input").fill(no_match_query)
    page.locator("#empty-search").wait_for(state="visible")
    assert page.locator("#empty-search").inner_text().strip() == "没有找到符合条件的片段"
    assert page.locator("#search-count").inner_text().strip() == "0 处"
    assert page.locator("#search-results button[data-result-index]").count() == 0

    results = search_and_check_count(page, base_url, SMOKE_QUERY)
    assert len(results) == 1, f"发言人和关键词组合筛选应命中一个片段：{results}"
    assert int(results[0]["segment_index"]) == 0
    hit = choose_search_result(page, base_url, SMOKE_QUERY, 0)
    assert int(hit["segment_index"]) == 0
    assert rows.nth(0).is_visible() and rows.nth(1).is_hidden(), (
        "搜索定位后说话人和关键词筛选结果不正确。"
    )

    expected_txt = (
        "[00:00:01:000–00:00:03:500] 甲方："
        "发布计划将在四月开始，风险清单待确认。\n"
    )
    expected_markdown = (
        "# 发言人摘要：甲方\n\n"
        "**00:00:01:000–00:00:03:500** 甲方："
        "发布计划将在四月开始，风险清单待确认。\n"
    )
    for format_name, expected in (("txt", expected_txt), ("markdown", expected_markdown)):
        page.locator("#speaker-export-format").select_option(format_name)
        with page.expect_download(timeout=30_000) as download_event:
            page.locator("#speaker-export").click()
        download_path = downloads / f"filtered.{format_name}"
        download_event.value.save_as(download_path)
        actual = download_path.read_text(encoding="utf-8")
        assert actual == expected, (
            f"按发言人与关键词筛选的 {format_name.upper()} 内容不符："
            f"{actual!r} != {expected!r}"
        )


def run() -> None:
    for fixture in (SMOKE_AUDIO, SMOKE_SUBTITLES):
        if not fixture.is_file():
            raise FileNotFoundError(f"找不到本地冒烟 fixture：{fixture}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke`，并将 "
            "`PLAYWRIGHT_BROWSERS_PATH` 指向已安装 Chromium 的缓存目录。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="transcript-search-fixture-smoke-") as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        seed_fixture_transcript(data_dir)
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
                verify_fixture_search_and_exports(page, base_url, downloads)
                if browser_errors:
                    raise AssertionError(
                        "浏览器检查发现 console.error、页面异常或 HTTP 5xx：\n"
                        + "\n".join(browser_errors)
                    )
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print("通过：本地字幕搜索、发言人/关键词筛选、回听定位和 TXT/Markdown 导出。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--asr",
        action="store_true",
        help="上传录音并运行完整的真实 ASR 冒烟流程。",
    )
    arguments = parser.parse_args()
    (run_asr if arguments.asr else run)()
