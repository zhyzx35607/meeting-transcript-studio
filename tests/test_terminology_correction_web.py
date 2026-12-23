"""批量纠词的保存、恢复与字幕导出冒烟验证。"""

from __future__ import annotations

import importlib
import json
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

import pytest
from test_speaker_stats_web import _run_real_app

from meeting_transcript_studio.web import TranscriptRequestHandler


def _load_playwright():
    try:
        return importlib.import_module("playwright.sync_api")
    except ImportError as error:
        if os.environ.get("MTS_REQUIRE_BROWSER_SMOKE") == "1":
            pytest.fail(f"缺少 browser-smoke 依赖，无法完成真实浏览器验证：{error}")
        pytest.skip("安装 browser-smoke 依赖后运行浏览器纠词验证")


def _launch_browser(playwright, runtime):
    try:
        return runtime.chromium.launch(headless=True)
    except playwright.Error as error:
        if os.environ.get("MTS_REQUIRE_BROWSER_SMOKE") == "1":
            pytest.fail(f"未安装 Playwright Chromium，无法完成真实浏览器验证：{error}")
        pytest.skip(f"未安装 Playwright Chromium：{error}")


@contextmanager
def _serve_record(path: Path) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), TranscriptRequestHandler)
    server.transcript_path = path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _request(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    request = Request(
        url,
        data=(
            json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        ),
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read())


def test_batch_correction_survives_restart_exports_and_undoes(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = [
        {
            "id": "segment-1",
            "start": 0.0,
            "end": 1.2,
            "text": "Orion 将于周五上线。",
            "speaker": "林青",
        },
        {
            "id": "segment-2",
            "start": 1.3,
            "end": 3.0,
            "text": "Orion 已获 Orion 团队确认。",
            "speaker": "周宁",
        },
    ]
    save_request = {"segments": original, "speakers": ["林青", "周宁"]}

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", save_request)
        created_marker = _request(
            f"{base_url}/api/chapter-markers",
            {"title": "上线计划", "time": 0.5},
        )["marker"]
        saved_before_preview = transcript_path.read_bytes()
        draft_segments = [dict(segment) for segment in original]
        draft_segments[0]["text"] = "编辑中的 Orion 草稿。"
        draft_preview = _request(
            f"{base_url}/api/replace/preview",
            {"find": "Orion", "replacement": "天枢", "segments": draft_segments},
        )
        assert draft_preview["count"] == 3
        assert draft_preview["matches"][0]["before"] == "编辑中的 Orion 草稿。"
        assert transcript_path.read_bytes() == saved_before_preview

        preview = _request(
            f"{base_url}/api/replace/preview",
            {"find": "Orion", "replacement": "天枢"},
        )
        matches = preview["matches"]
        assert preview["count"] == 3
        assert [match["before"] for match in matches] == [
            original[0]["text"],
            original[1]["text"],
            original[1]["text"],
        ]
        assert [match["after"] for match in matches] == [
            "天枢 将于周五上线。",
            "天枢 已获 Orion 团队确认。",
            "Orion 已获 天枢 团队确认。",
        ]
        assert transcript_path.read_bytes() == saved_before_preview

        no_selection = _request(
            f"{base_url}/api/replace/apply",
            {"find": "Orion", "replacement": "天枢", "selected": []},
        )
        assert no_selection["replaced"] == 0
        assert no_selection["segments"] == original
        assert transcript_path.read_bytes() == saved_before_preview

        selected_ids = [match["id"] for match in matches[:-1]]
        applied = _request(
            f"{base_url}/api/replace/apply",
            {"find": "Orion", "replacement": "天枢", "selected": selected_ids},
        )
        updated = applied["segments"]
        assert applied["replaced"] == 2
        assert [segment["text"] for segment in updated] == [
            "天枢 将于周五上线。",
            "天枢 已获 Orion 团队确认。",
        ]
        assert [(segment["start"], segment["end"], segment["speaker"]) for segment in updated] == [
            (segment["start"], segment["end"], segment["speaker"]) for segment in original
        ]
        assert [segment["id"] for segment in updated] == [segment["id"] for segment in original]

    with _serve_record(transcript_path) as base_url:
        restored = _request(f"{base_url}/api/transcript")
        assert restored["segments"] == updated
        assert restored["can_undo"] is True
        markers = _request(f"{base_url}/api/chapter-markers")["markers"]
        assert markers == [created_marker]

        request = Request(
            f"{base_url}/api/export",
            data=json.dumps({"format": "srt"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            srt = response.read().decode("utf-8")
            assert response.headers["Content-Disposition"].endswith('filename="transcript.srt"')
        assert "00:00:00,000 --> 00:00:01,200\n林青：天枢 将于周五上线。" in srt
        assert "00:00:01,300 --> 00:00:03,000\n周宁：天枢 已获 Orion 团队确认。" in srt

        undone = _request(f"{base_url}/api/undo", {})
        assert undone["undone"] is True
        assert undone["segments"] == original
        assert _request(f"{base_url}/api/transcript")["can_undo"] is False


def test_undo_preserves_later_edits_and_manual_term_rewrite(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = [
        {"start": 0.0, "end": 1.2, "text": "Orion 项目已确认", "speaker": "林青"},
        {"start": 1.3, "end": 3.0, "text": "Orion 团队负责。", "speaker": "周宁"},
    ]

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": original})
        preview = _request(
            f"{base_url}/api/replace/preview",
            {"find": "Orion", "replacement": "天枢"},
        )
        applied = _request(
            f"{base_url}/api/replace/apply",
            {
                "find": "Orion",
                "replacement": "天枢",
                "selected": [match["id"] for match in preview["matches"]],
            },
        )

        edited = [dict(segment) for segment in applied["segments"]]
        edited[0]["text"] = "天枢 项目已确认，下周跟进"
        edited[1]["text"] = "北辰 团队负责。"
        _request(f"{base_url}/api/transcript/save", {"segments": edited})

        undone = _request(f"{base_url}/api/undo", {})
        assert [segment["text"] for segment in undone["segments"]] == [
            "Orion 项目已确认，下周跟进",
            "北辰 团队负责。",
        ]
        assert [
            (segment["start"], segment["end"], segment["speaker"]) for segment in undone["segments"]
        ] == [(segment["start"], segment["end"], segment["speaker"]) for segment in original]


def test_empty_replacement_can_be_undone_after_deleting_entire_segment(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    original = [{"start": 0.0, "end": 1.2, "text": "Orion", "speaker": "林青"}]

    with _serve_record(transcript_path) as base_url:
        _request(f"{base_url}/api/transcript/save", {"segments": original})
        preview = _request(
            f"{base_url}/api/replace/preview",
            {"find": "Orion", "replacement": ""},
        )
        assert preview["count"] == 1
        applied = _request(
            f"{base_url}/api/replace/apply",
            {"find": "Orion", "replacement": "", "selected": [preview["matches"][0]["id"]]},
        )
        assert applied["segments"][0]["text"] == ""

        undone = _request(f"{base_url}/api/undo", {})
        assert undone["undone"] is True
        assert undone["segments"] == original


def test_editing_segment_invalidates_preview_and_keeps_latest_selected_text(
    tmp_path: Path,
) -> None:
    playwright = _load_playwright()
    with _run_real_app(tmp_path / "meeting-data") as base_url, playwright.sync_playwright() as runtime:
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()

            page.locator("#replace-find").fill("乙方")
            page.locator("#replace-with").fill("合作方")
            page.locator("#preview-replacement").click()
            page.wait_for_function(
                "document.querySelector('#replacement-status').textContent.includes('找到 2 处匹配')"
            )
            matches = page.locator("#correction-preview input[data-match-id]")
            assert matches.count() == 2
            assert page.locator("#correction-preview .replacement-row button.replacement-seek").count() == 2
            matches.nth(1).uncheck()

            page.locator('#segment-list [data-action="edit"]').nth(1).click()
            editor = page.locator('#segment-list [aria-label="校对第 2 段文字"]')
            editor.fill("乙方说明更新后的背景")
            assert page.locator("#correction-preview").is_hidden()
            assert page.locator("#correction-preview input[data-match-id]").count() == 0
            assert page.locator("#correction-actions").is_hidden()

            page.locator("#preview-replacement").click()
            page.wait_for_function(
                "document.querySelector('#replacement-status').textContent.includes('找到 2 处匹配')"
            )
            matches = page.locator("#correction-preview input[data-match-id]")
            matches.nth(1).uncheck()

            page.evaluate("""() => {
                const originalFetch = window.fetch.bind(window);
                window.fetch = async (input, options) => {
                    if (String(input).includes('/api/replace/apply')) {
                        await new Promise((resolve) => setTimeout(resolve, 400));
                    }
                    return originalFetch(input, options);
                };
            }""")
            apply_requests: list[str] = []
            page.on(
                "request",
                lambda request: apply_requests.append(request.url)
                if request.url.endswith("/api/replace/apply")
                else None,
            )
            apply_button = page.locator("#apply-corrections")
            apply_button.click()
            assert apply_button.is_disabled()
            page.evaluate("""() => document.querySelector('#apply-corrections').dispatchEvent(
                new MouseEvent('click', { bubbles: true })
            )""")
            page.wait_for_function(
                "document.querySelector('#replacement-status').textContent.includes('已修正 1 处')"
            )
            assert len(apply_requests) == 1

            page.reload()
            page.locator('#segment-list [data-action="edit"]').nth(1).click()
            editor = page.locator('#segment-list [aria-label="校对第 2 段文字"]')
            assert editor.input_value() == "合作方说明更新后的背景"
            page.locator('#segment-list [data-index="3"] [data-action="edit"]').click()
            editor = page.locator('#segment-list [aria-label="校对第 4 段文字"]')
            assert editor.input_value() == "乙方提出建议"
        finally:
            browser.close()


def test_unsaved_segment_edit_survives_immediate_reload(tmp_path: Path) -> None:
    playwright = _load_playwright()
    with _run_real_app(tmp_path / "meeting-data") as base_url, playwright.sync_playwright() as runtime:
        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.evaluate("""() => {
                const originalSetTimeout = window.setTimeout.bind(window);
                window.setTimeout = (callback, delay, ...args) => originalSetTimeout(
                    callback,
                    delay === 300 ? 60000 : delay,
                    ...args,
                );
            }""")

            page.locator('#segment-list [data-action="edit"]').first.click()
            page.locator('#segment-list [aria-label="校对第 1 段文字"]').fill("刷新前尚未触发自动保存")
            with urlopen(f"{base_url}/api/transcript") as response:
                saved = json.loads(response.read())
            assert saved["segments"][0]["text"] == "甲方介绍议题"

            page.reload()
            editor = page.locator('#segment-list [aria-label="校对第 1 段文字"]')
            editor.wait_for()
            assert editor.input_value() == "刷新前尚未触发自动保存"
        finally:
            browser.close()


def test_replacement_preview_cannot_seek_across_meetings_and_clears_missing_audio(
    tmp_path: Path,
) -> None:
    playwright = _load_playwright()
    data_dir = tmp_path / "meeting-data"
    audio_meeting_id = "a" * 32
    no_audio_meeting_id = "b" * 32
    audio_meeting_dir = data_dir / "meetings" / audio_meeting_id
    audio_meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{audio_meeting_id}.wav"
    (audio_meeting_dir / audio_name).write_bytes(
        (Path(__file__).parent / "fixtures" / "short.wav").read_bytes()
    )
    (audio_meeting_dir / "transcript.json").write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 2.0, "end": 4.0, "text": "Aurora 项目已经启动。", "speaker": "林然"}
                ],
                "speakers": ["林然"],
                "speaker_colors": {},
                "audio_source": audio_name,
                "audio_duration": 11.0,
                "meeting_name": "音频搜索会议",
                "meeting_date": "2026-04-10",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    no_audio_meeting_dir = data_dir / "meetings" / no_audio_meeting_id
    no_audio_meeting_dir.mkdir(parents=True)
    (no_audio_meeting_dir / "transcript.json").write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 1.0, "end": 2.0, "text": "NoAudioMarker 会议记录。", "speaker": "周宁"}
                ],
                "speakers": ["周宁"],
                "speaker_colors": {},
                "meeting_name": "无录音搜索会议",
                "meeting_date": "2026-04-11",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _run_real_app(data_dir) as base_url, playwright.sync_playwright() as runtime:

        browser = _launch_browser(playwright, runtime)
        try:
            page = browser.new_page()
            page.goto(base_url)
            page.locator("#segment-list .segment").first.wait_for()
            page.locator("#meeting-search-meeting option").filter(
                has_text="音频搜索会议"
            ).wait_for(state="attached")

            page.locator("#replace-find").fill("乙方")
            page.locator("#replace-with").fill("合作方")
            page.locator("#preview-replacement").click()
            page.wait_for_function(
                "document.querySelector('#replacement-status').textContent.includes('找到 2 处匹配')"
            )
            page.evaluate(
                "window.__staleReplacementTimestamp = "
                "document.querySelector('#correction-preview button[data-match-start]')"
            )

            page.locator("#meeting-search-meeting").select_option(audio_meeting_id)
            page.locator("#meeting-search-query").fill("Aurora")
            page.wait_for_function(
                "document.querySelector('#meeting-search-results').textContent.includes('Aurora')"
            )
            page.locator("#meeting-search-results .meeting-search-result").first.wait_for()
            page.locator("#meeting-search-results .meeting-search-result").first.click()
            page.wait_for_function(
                "document.querySelector('#meeting-search-status').textContent.includes('已定位到')"
            )
            page.wait_for_function(
                "document.querySelector('#audio-player').readyState >= 1 "
                "&& document.querySelector('#audio-player').duration > 5"
            )
            assert page.locator("#segment-list .segment").first.inner_text().find("Aurora") >= 0

            stale_click = page.evaluate("""() => {
                const audio = document.querySelector('#audio-player');
                audio.pause();
                audio.currentTime = 5;
                let prototype = audio;
                while (prototype && !Object.getOwnPropertyDescriptor(prototype, 'currentTime')) {
                    prototype = Object.getPrototypeOf(prototype);
                }
                const descriptor = Object.getOwnPropertyDescriptor(prototype, 'currentTime');
                window.__replacementSeekCalls = [];
                window.__replacementPlayCalls = 0;
                Object.defineProperty(audio, 'currentTime', {
                    configurable: true,
                    get() { return descriptor.get.call(this); },
                    set(value) {
                        window.__replacementSeekCalls.push(Number(value));
                        descriptor.set.call(this, value);
                    },
                });
                const originalPlay = audio.play.bind(audio);
                audio.play = (...args) => {
                    window.__replacementPlayCalls += 1;
                    return originalPlay(...args);
                };
                const stale = window.__staleReplacementTimestamp;
                document.querySelector('#correction-preview').append(stale);
                stale.click();
                return {
                    meetingId: stale.dataset.meetingId,
                    time: audio.currentTime,
                    paused: audio.paused,
                    seekCalls: window.__replacementSeekCalls,
                    playCalls: window.__replacementPlayCalls,
                };
            }""")
            assert stale_click["meetingId"] == "legacy"
            assert stale_click["time"] == pytest.approx(5.0, abs=0.1)
            assert stale_click["paused"] is True
            assert stale_click["seekCalls"] == []
            assert stale_click["playCalls"] == 0

            page.locator("#meeting-search-meeting").select_option(no_audio_meeting_id)
            page.locator("#meeting-search-query").fill("NoAudioMarker")
            page.wait_for_function(
                "document.querySelector('#meeting-search-results').textContent.includes('NoAudioMarker')"
            )
            page.locator("#meeting-search-results .meeting-search-result").first.wait_for()
            page.locator("#meeting-search-results .meeting-search-result").first.click()
            page.wait_for_function(
                "document.querySelector('#meeting-search-status').textContent.includes('没有可播放的录音')"
            )
            page.wait_for_function("""() =>
                !document.querySelector('#audio-player').hasAttribute('src')
                && !document.querySelector('#video-player').hasAttribute('src')
                && document.querySelector('#player-card').hidden
            """)
            assert page.locator("#player-card").is_hidden()
            assert page.locator("#audio-player").get_attribute("src") is None
            assert page.locator("#video-player").get_attribute("src") is None
        finally:
            browser.close()
