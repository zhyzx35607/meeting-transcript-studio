"""用真实录音和浏览器验证发言人批量改名后的全场同步。

运行前安装浏览器冒烟依赖并准备 Chromium：
    uv sync --extra browser-smoke
    uv run playwright install chromium
    uv run python scripts/smoke_speaker_renaming.py
"""

from __future__ import annotations

import os
import tempfile
import wave
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page
from smoke_action_items import (
    RECORDING,
    action_items,
    start_app,
    stop_app,
    transcript_record,
    unused_port,
    wait_for_server,
    wait_for_transcription,
)

OLD_NAMES = ("待替换发言人甲", "待替换发言人乙")
NEW_NAMES = ("会议发言人甲", "会议发言人乙")
ACTION_TEXT = "发言人改名冒烟：复核本次会议记录"
SECOND_RECORDING = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "short.wav"


def combine_recordings(output_path: Path) -> None:
    """Join two real fixture recordings with silence so ASR yields multiple segments."""
    with wave.open(str(RECORDING), "rb") as first, wave.open(str(SECOND_RECORDING), "rb") as second:
        first_params = first.getparams()
        second_params = second.getparams()
        format_fields = ("nchannels", "sampwidth", "framerate", "comptype", "compname")
        if any(getattr(first_params, field) != getattr(second_params, field) for field in format_fields):
            raise ValueError("浏览器冒烟录音夹具的 WAV 格式必须一致。")
        first_frames = first.readframes(first_params.nframes)
        second_frames = second.readframes(second_params.nframes)

    silence = b"\0" * first_params.sampwidth * first_params.nchannels * first_params.framerate * 2
    with wave.open(str(output_path), "wb") as combined:
        combined.setparams(first_params._replace(nframes=0))
        combined.writeframes(first_frames + silence + second_frames)


def srt_timestamp(seconds: float) -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{milliseconds:03}"


def label_segment(page: Page, index: int, speaker: str) -> None:
    page.locator(f'#segment-list .segment[data-index="{index}"] [data-segment-select]').check()
    page.locator("#bulk-speaker").select_option(label=speaker)
    page.locator("#apply-speaker").click()
    page.wait_for_function(
        """async ({index, speaker}) => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.segments[index]?.speaker === speaker;
        }""",
        arg={"index": index, "speaker": speaker},
        timeout=30_000,
    )


def play_original_audio(page: Page) -> None:
    player = page.locator("#audio-player")
    assert player.is_visible(), "上传的原始录音播放器未显示。"
    player.evaluate("element => element.play()")
    page.wait_for_function(
        "document.querySelector('#audio-player').currentTime > 0.3",
        timeout=15_000,
    )
    player.evaluate("element => element.pause()")


def edit_first_segment(page: Page, base_url: str, original_text: str) -> str:
    edited_text = f"{original_text} [已校对]"
    row = page.locator('#segment-list .segment[data-index="0"]')
    row.locator('[data-action="edit"]').click()
    row.locator(".segment-editor").fill(edited_text)
    row.locator('[data-action="edit"]').click()
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/transcript');
          const record = await response.json();
          return record.segments[0]?.text === expected;
        }""",
        arg=edited_text,
        timeout=30_000,
    )
    return edited_text


def create_action_item(page: Page, base_url: str) -> dict[str, object]:
    segment = page.locator('#segment-list .segment[data-index="0"]')
    segment.locator('button[data-action="add-action-item"]').click()
    form = page.locator('#segment-list .segment[data-index="0"] .action-item-form')
    form.locator('[name="text"]').fill(ACTION_TEXT)
    form.locator('[name="assignee"]').fill(OLD_NAMES[0])
    form.locator('button[data-action="save-action-item"]').click()
    page.wait_for_function(
        """async expected => {
          const response = await fetch('/api/action-items?status=all');
          const data = await response.json();
          return data.items.length === 1 && data.items[0].text === expected;
        }""",
        arg=ACTION_TEXT,
        timeout=30_000,
    )
    items = action_items(base_url)
    assert len(items) == 1
    item = items[0]
    assert item["speaker"] == OLD_NAMES[0]
    assert item["assignee"] == OLD_NAMES[0]
    return item


def rename_all_speakers(page: Page) -> None:
    inputs = page.locator("#speaker-list input[data-original-speaker]")
    assert inputs.count() == len(OLD_NAMES), f"预期 2 位发言人，实际 {inputs.count()} 位。"
    actual_old_names = [inputs.nth(index).get_attribute("data-original-speaker") for index in range(inputs.count())]
    assert tuple(actual_old_names) == OLD_NAMES, f"发言人列表不符：{actual_old_names}"
    for index, new_name in enumerate(NEW_NAMES):
        inputs.nth(index).fill(new_name)
    page.locator("#apply-speaker-renames").click()
    page.get_by_text("已统一更新 2 位发言人的姓名。", exact=True).wait_for(timeout=30_000)


def verify_after_refresh(
    page: Page,
    base_url: str,
    download_dir: Path,
    original_segments: list[dict[str, object]],
) -> None:
    page.reload(wait_until="networkidle")
    for name in NEW_NAMES:
        page.locator("#speaker-summary .speaker-stat-name", has_text=name).wait_for(timeout=30_000)
    refreshed_record = transcript_record(base_url)
    stats = {row["speaker"]: row for row in refreshed_record["speaker_stats"]}
    for name in NEW_NAMES:
        assert stats[name]["count"] == 1
    for index, name in enumerate(NEW_NAMES):
        segment = page.locator(f'#segment-list .segment[data-index="{index}"]')
        assert segment.get_attribute("data-speaker") == name
        assert segment.locator(".segment-speaker-label").inner_text() == name

    item_row = page.locator("#action-items-list .action-item").filter(has_text=ACTION_TEXT)
    item_row.wait_for(timeout=30_000)
    assert item_row.locator('[name="assignee"]').input_value() == NEW_NAMES[0]
    assert NEW_NAMES[0] in item_row.locator("[data-action-item-seek]").inner_text()
    assert all(old_name not in item_row.inner_text() for old_name in OLD_NAMES)
    saved_item = action_items(base_url)[0]
    assert saved_item["speaker"] == NEW_NAMES[0]
    assert saved_item["assignee"] == NEW_NAMES[0]

    for format_name, timestamp_separator in (("srt", ","), ("vtt", ".")):
        with page.expect_download(timeout=30_000) as event:
            page.locator("#export-format").select_option(format_name)
            page.locator(".export-button").click()
        subtitle_path = download_dir / f"speaker-renaming.{format_name}"
        event.value.save_as(subtitle_path)
        subtitle = subtitle_path.read_text(encoding="utf-8")
        if format_name == "vtt":
            assert subtitle.startswith("WEBVTT\n\n"), "WebVTT 缺少文件头。"
        for index, segment in enumerate(original_segments):
            start = srt_timestamp(segment["start"]).replace(",", timestamp_separator)
            end = srt_timestamp(segment["end"]).replace(",", timestamp_separator)
            cue = f"{start} --> {end}\n"
            text = str(segment["text"])
            if index < len(NEW_NAMES):
                text = f"{NEW_NAMES[index]}：{text}"
            assert cue + text in subtitle, (
                f"{format_name.upper()} 未导出原片段时间轴、文本或说话人：{cue + text}"
            )
        assert all(old_name not in subtitle for old_name in OLD_NAMES), (
            f"{format_name.upper()} 仍包含旧发言人姓名。"
        )


def run() -> None:
    if not RECORDING.is_file():
        raise FileNotFoundError(f"找不到脱敏冒烟录音：{RECORDING}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请运行 `uv sync --extra browser-smoke` 并执行 `uv run playwright install chromium`。"
        ) from error

    with tempfile.TemporaryDirectory(prefix="meeting-speaker-renaming-smoke-") as temporary:
        temp_dir = Path(temporary)
        recording = temp_dir / "smoke-meeting.wav"
        combine_recordings(recording)
        environment = os.environ.copy()
        environment["TMPDIR"] = str(temp_dir)
        environment["MTS_DATA_DIR"] = str(temp_dir / "meeting-data")
        environment["MTS_LANGUAGE"] = "en"
        environment.setdefault("MTS_MODEL", "tiny.en")
        environment.setdefault(
            "MTS_MODEL_CACHE",
            str(Path(tempfile.gettempdir()) / "meeting-transcript-studio" / "models"),
        )
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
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
                page.locator("#file-input").set_input_files(recording)
                wait_for_transcription(page)
                play_original_audio(page)

                record = transcript_record(base_url)
                segments = record["segments"]
                recognized = " ".join(str(segment["text"]) for segment in segments)
                assert "Orion will launch in April".casefold() in recognized.casefold(), (
                    f"真实转写未包含预期原话：{recognized}"
                )
                assert len(segments) >= 2, "真实转写至少需要两个片段才能验证批量改名。"

                edited_text = edit_first_segment(page, base_url, str(segments[0]["text"]))
                stop_app(app)
                app = start_app(port, environment, log_path)
                wait_for_server(app, base_url)
                page.goto(base_url, wait_until="networkidle")
                page.locator('#segment-list .segment[data-index="0"]').wait_for(timeout=30_000)
                record = transcript_record(base_url)
                segments = record["segments"]
                assert segments[0]["text"] == edited_text, "校对后的转写在服务重启后未保留。"
                assert record["audio_available"] is True, "服务重启后未恢复原始录音。"
                play_original_audio(page)

                for name in OLD_NAMES:
                    page.locator("#new-speaker-name").fill(name)
                    page.locator("#add-speaker").click()
                label_segment(page, 0, OLD_NAMES[0])
                label_segment(page, 1, OLD_NAMES[1])
                create_action_item(page, base_url)
                rename_all_speakers(page)

                renamed_record = transcript_record(base_url)
                assert renamed_record["speakers"] == list(NEW_NAMES)
                original_segments = record["segments"]
                rename_map = dict(zip(OLD_NAMES, NEW_NAMES))
                assert [renamed_record["segments"][i]["speaker"] for i in range(2)] == [
                    rename_map[OLD_NAMES[0]], rename_map[OLD_NAMES[1]]
                ]
                verify_after_refresh(page, base_url, downloads, original_segments)
            finally:
                if app.poll() is None:
                    stop_app(app)
                context.close()
                browser.close()
                if log_path.exists():
                    log = log_path.read_text(encoding="utf-8", errors="replace")
                    if "Traceback" in log:
                        raise RuntimeError(f"网页服务日志包含异常：\n{log}")

    print(
        "通过：真实录音转写、批量改名、刷新持久化、发言统计、行动项，以及 SRT 和 WebVTT 时间轴、文本、说话人导出。"
    )


if __name__ == "__main__":
    run()
