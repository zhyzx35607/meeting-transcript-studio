"""通过真实音频和浏览器验证决策创建、编辑、删除、重启恢复及原声回听。

    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv sync --locked --extra browser-smoke
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv run playwright install chromium
    UV_PROJECT_ENVIRONMENT="${TMPDIR}/venv" uv run python scripts/smoke_decision_log.py

默认上传仓库中的原创 WAV 录音并调用真实 faster-whisper 转写。
可用 MTS_SMOKE_AUDIO 指定会议录音，用 MTS_LANGUAGE、MTS_MODEL 选择语言与模型。
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import (
    RECORDING,
    ROOT,
    SEARCH_PHRASE,
    start_app,
    stop_app,
    transcript_segments,
    unused_port,
    wait_for_segments,
    wait_for_server,
)

if TYPE_CHECKING:
    from playwright.sync_api import Page


def report(message: str) -> None:
    print(f"[决策真实音频冒烟] {message}", flush=True)


def decisions(base_url: str) -> list[dict[str, object]]:
    with urllib.request.urlopen(f"{base_url}/api/decisions", timeout=10) as response:
        return json.loads(response.read())["decisions"]


def create_from_segment(
    page: Page, base_url: str, index: int, title: str
) -> dict[str, object]:
    count = len(decisions(base_url))
    segment = page.locator(f'.segment[data-index="{index}"]')
    segment.locator("[data-create-decision]").click()
    segment.locator('[name="title"]').fill(title)
    segment.locator("[data-decision-create]").click()
    page.wait_for_function(
        "count => document.querySelectorAll('[data-decision-id]').length === count",
        arg=count + 1,
    )
    return next(item for item in decisions(base_url) if item["title"] == title)


def verify_replay(page: Page, decision: dict[str, object]) -> None:
    player = page.locator("#audio-player")
    target = float(decision["start"])
    offset = player.evaluate(
        """(audio, target) => {
          audio.pause();
          const offset = Math.abs(audio.duration * 0.5 - target) > 0.2
            ? audio.duration * 0.5 : audio.duration * 0.8;
          audio.currentTime = offset;
          return offset;
        }""",
        target,
    )
    page.wait_for_function(
        "offset => Math.abs(document.querySelector('#audio-player').currentTime - offset) < 0.05",
        arg=offset,
    )
    player.evaluate(
        """audio => {
          window.__decisionSeekTime = null;
          audio.addEventListener('seeked', () => {
            window.__decisionSeekTime = audio.currentTime;
          }, { once: true });
        }"""
    )
    row = page.locator(f'[data-decision-id="{decision["id"]}"]')
    assert str(decision["source_text"]) in row.inner_text()
    assert str(decision["speaker"]) in row.inner_text()
    row.locator("[data-decision-seek]").click()
    page.wait_for_function("window.__decisionSeekTime !== null", timeout=15_000)
    seeked = float(page.evaluate("window.__decisionSeekTime"))
    assert math.isclose(seeked, target, abs_tol=0.1), f"原声定位错误：{seeked} != {target}"
    page.wait_for_function(
        """target => {
          const audio = document.querySelector('#audio-player');
          return !audio.paused && audio.currentTime > target + 0.02;
        }""",
        arg=target,
        timeout=15_000,
    )
    source = page.locator(f'.segment[data-index="{decision["segment_index"]}"]')
    assert source.is_visible(), "点击决策后没有显示对应转写片段"
    assert str(decision["segment_text"]) in source.inner_text()
    player.evaluate("audio => audio.pause()")


def run() -> None:
    from playwright.sync_api import sync_playwright

    recording = Path(os.environ.get("MTS_SMOKE_AUDIO", str(RECORDING))).resolve()
    if not recording.is_file():
        raise FileNotFoundError(f"找不到冒烟录音：{recording}")
    report(f"输入 WAV 已就绪：{recording.name}")
    environment = os.environ.copy()
    environment.setdefault("MTS_LANGUAGE", "en")
    environment.setdefault("MTS_MODEL", "tiny.en" if environment["MTS_LANGUAGE"] == "en" else "tiny")
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"

    with tempfile.TemporaryDirectory(prefix=".decision-smoke-", dir=ROOT) as temporary:
        temporary_path = Path(temporary)
        environment.setdefault("MTS_MODEL_CACHE", str(temporary_path / "models"))
        environment["MTS_DATA_DIR"] = str(temporary_path / "meeting-data")
        log_path = temporary_path / "server.log"
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_default_timeout(30_000)
            page.on("dialog", lambda dialog: dialog.accept())
            app = start_app(port, environment, log_path)
            try:
                wait_for_server(app, base_url)
                report("真实工作台服务已启动，准备通过网页上传音频")
                page.goto(base_url, wait_until="networkidle")
                page.locator("#file-input").set_input_files(recording)
                wait_for_segments(page)
                segments = transcript_segments(base_url)
                report(f"真实转写入口返回 {len(segments)} 个片段")
                if recording == RECORDING.resolve():
                    recognized = " ".join(str(segment["text"]) for segment in segments)
                    assert SEARCH_PHRASE.casefold() in recognized.casefold(), recognized
                targets = list(dict.fromkeys(float(segment["start"]) for segment in segments))
                assert len(targets) >= 2, "真实录音需转写出至少两个不同时间位置的片段"
                indexes = [
                    next(i for i, segment in enumerate(segments) if segment["start"] == start)
                    for start in targets[:2]
                ]
                for index, name in zip(indexes, ("会议主持人", "项目负责人")):
                    page.locator("#new-speaker-name").fill(name)
                    page.locator("#add-speaker").click()
                    page.locator(f'.segment[data-index="{index}"] [data-field="speaker"]').select_option(name)
                page.wait_for_function(
                    """async indexes => {
                      const data = await (await fetch('/api/transcript')).json();
                      return data.segments[indexes[0]].speaker === '会议主持人'
                        && data.segments[indexes[1]].speaker === '项目负责人';
                    }""",
                    arg=indexes,
                )
                segments = transcript_segments(base_url)
                report("两条不同时间位置的真实转写片段已关联说话人")
                first = create_from_segment(page, base_url, indexes[0], "确认第一项会议安排")
                second = create_from_segment(page, base_url, indexes[1], "确认后续执行安排")
                report("已从真实转写创建两条决策")
                row = page.locator(f'[data-decision-id="{first["id"]}"]')
                row.locator("[data-decision-title]").fill("确认第一项会议安排并执行")
                with page.expect_response(lambda response: response.request.method == "PATCH"):
                    row.locator("[data-decision-save]").click()
                disposable = create_from_segment(page, base_url, indexes[0], "待删除的会议决策")
                page.locator(
                    f'[data-decision-id="{disposable["id"]}"] [data-decision-delete]'
                ).click()
                page.wait_for_function("document.querySelectorAll('[data-decision-id]').length === 2")
                saved = decisions(base_url)
                assert saved[0]["title"] == "确认第一项会议安排并执行"
                assert [item["id"] for item in saved] == [first["id"], second["id"]]
                # 读取服务端最新转写，避免把浏览器中尚未落盘的旧快照当作锚点基准。
                segments = transcript_segments(base_url)
                expected_speakers = {
                    indexes[0]: "会议主持人",
                    indexes[1]: "项目负责人",
                }
                for index, speaker in expected_speakers.items():
                    assert segments[index]["speaker"] == speaker, (
                        f"转写说话人未持久化：segment[{index}]={segments[index]!r}"
                    )
                for item in saved:
                    segment = segments[int(item["segment_index"])]
                    anchor = (item["start"], item["end"], item["speaker"])
                    expected_anchor = (segment["start"], segment["end"], segment["speaker"])
                    assert anchor == expected_anchor, (
                        f"决策锚点不一致：decision={item!r}; "
                        f"segment[{item['segment_index']}]={segment!r}"
                    )
                    assert item["source_text"] in segment["text"]
                report("决策编辑、临时决策删除及原文/说话人/时间锚点校验通过")

                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                wait_for_segments(page)
                page.wait_for_function("document.querySelectorAll('[data-decision-id]').length === 2")
                assert decisions(base_url) == saved, "重启后决策内容或原文锚点发生变化"
                report("工作台重启后成功恢复转写和两条完整决策")
                for item in saved:
                    verify_replay(page, item)
                    report(f"决策原声回听已定位到 {float(item['start']):.2f}s")
            except Exception:
                print(log_path.read_text(encoding="utf-8", errors="replace"))
                raise
            finally:
                if app.poll() is None:
                    stop_app(app)
                browser.close()

    print("通过：真实音频转写、两条决策创建与编辑、删除、说话人及时间锚点保存、重启恢复和点击原声回听。")


if __name__ == "__main__":
    run()
