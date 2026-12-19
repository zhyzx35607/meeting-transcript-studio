"""Exercise transcript action-item workflows in a real browser."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _unused_port() -> int:
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        return int(reservation.getsockname()[1])


def _start_app(port: int, data_dir: Path) -> subprocess.Popen[bytes]:
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "meeting_transcript_studio.cli",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env={**os.environ, "MTS_DATA_DIR": str(data_dir), "PYTHONUNBUFFERED": "1"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("会议转写工作台未能启动")
        try:
            with urlopen(base_url, timeout=0.5) as response:
                if response.status == 200:
                    return process
        except (OSError, URLError):
            time.sleep(0.05)
    _stop_app(process)
    raise RuntimeError("等待会议转写工作台启动超时")


def _stop_app(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _save_transcript(base_url: str, *, include_candidate: bool = False) -> None:
    payload = {
        "segments": [
            {
                "start": 1.25,
                "end": 3.0,
                "text": "今天的天气很晴朗。",
                "speaker": "发言人甲",
            }
        ]
    }
    if include_candidate:
        payload["segments"].append(
            {
                "start": 4.0,
                "end": 6.0,
                "text": "需要整理会议材料。",
                "speaker": "发言人乙",
            }
        )
    request = Request(
        f"{base_url}/api/transcript/save",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        assert response.status == 200


def test_action_items_browser_workflow_from_empty_state_to_markdown_export(
    tmp_path: Path,
) -> None:
    require_browser = os.environ.get("MTS_REQUIRE_BROWSER_SMOKE") == "1"
    if require_browser:
        try:
            import playwright.sync_api as playwright
        except ModuleNotFoundError as error:
            pytest.fail(f"缺少 browser-smoke 依赖，无法完成真实浏览器验证：{error}")
    else:
        playwright = pytest.importorskip(
            "playwright.sync_api", reason="安装 browser-smoke 依赖后运行行动项浏览器验证"
        )

    data_dir = tmp_path / "meeting-data"
    data_dir.mkdir()
    port = _unused_port()
    base_url = f"http://127.0.0.1:{port}"
    process = _start_app(port, data_dir)

    try:
        with playwright.sync_playwright() as runtime, ExitStack() as cleanup:
            try:
                browser = runtime.chromium.launch(headless=True)
            except playwright.Error as error:
                if require_browser:
                    pytest.fail(f"无法启动 Playwright Chromium，不能跳过真实浏览器验证：{error}")
                pytest.skip(f"未安装 Playwright Chromium：{error}")
            cleanup.callback(browser.close)

            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(15_000)
            page.goto(base_url, wait_until="networkidle")

            action_items = page.locator("#action-items-list")
            assert page.locator("#transcript-card").is_hidden()
            assert action_items.is_visible()
            assert "尚无转录内容" in action_items.inner_text()
            page.locator("#action-items-suggest").click()
            assert page.locator("#status").inner_text() == "请先导入并转写会议音频。"

            _save_transcript(base_url)
            page.reload(wait_until="networkidle")
            assert "还没有行动项，从某段转写旁添加一条吧。" in action_items.inner_text()

            segment = page.locator('#segment-list .segment[data-index="0"]')
            segment.wait_for()

            page.locator("#action-items-suggest").click()
            candidate_status = page.locator("#action-item-candidates-status")
            candidate_status.wait_for(state="visible")
            assert candidate_status.inner_text() == (
                "没有发现明确的待办表述。你可以从某段转写旁手动添加。"
            )
            assert page.locator("#status").inner_text() == "没有发现明确的行动项候选。"

            segment.locator('[data-action="add-action-item"]').click()
            form = page.locator('#segment-list .segment[data-index="0"] .action-item-form')
            form.wait_for()
            form.locator('[name="text"]').fill("整理会议纪要并发给大家。")
            form.locator('[data-action="save-action-item"]').click()

            item = page.locator("#action-items-list .action-item")
            item.wait_for()
            assert item.locator("[name='text']").input_value() == "整理会议纪要并发给大家。"
            assert item.locator("[name='assignee']").input_value() == ""
            assert item.locator("[name='assignee']").get_attribute("placeholder") == "未指定"
            assert item.locator("[name='due_date']").input_value() == ""
            due_date_label = item.locator("[name='due_date']").locator("..")
            assert due_date_label.inner_text() == "截止日期（未指定）"
            item.locator("[name='due_date']").fill("2026-12-20")
            assert due_date_label.inner_text() == "截止日期"
            item.locator("[name='due_date']").fill("")
            assert due_date_label.inner_text() == "截止日期（未指定）"
            assert page.locator('#action-items-assignee-filter option[value=""]').inner_text() == (
                "未指定"
            )
            source = item.locator(".action-item-source").inner_text()
            assert "发言人甲" in source
            assert "原文：今天的天气很晴朗。" in source

            with page.expect_download() as download_info:
                page.locator("#action-items-export-markdown").click()
            download = download_info.value
            assert download.suggested_filename == "会议行动项.md"
            export_path = tmp_path / download.suggested_filename
            download.save_as(export_path)
            markdown = export_path.read_text(encoding="utf-8")
            assert "整理会议纪要并发给大家。" in markdown
            assert "今天的天气很晴朗。" in markdown
            assert "负责人：未指定；截止日期：未指定" in markdown

            _save_transcript(base_url, include_candidate=True)
            page.reload(wait_until="networkidle")
            page.locator("#action-items-suggest").click()
            candidate = page.locator("#action-item-candidates-list .action-item-candidate")
            candidate.wait_for()
            assert action_items.locator(".action-item").count() == 1
            assert candidate.locator("[name='assignee']").input_value() == ""
            assert candidate.locator("[name='assignee']").get_attribute("placeholder") == "未指定"
            assert candidate.locator("[name='due_date']").input_value() == ""
            candidate_due_date_label = candidate.locator("[name='due_date']").locator("..")
            assert candidate_due_date_label.inner_text() == "截止日期（未指定）"
            candidate.locator("[name='due_date']").fill("2026-12-20")
            assert candidate_due_date_label.inner_text() == "截止日期"
            candidate.locator("[name='due_date']").fill("")
            assert candidate_due_date_label.inner_text() == "截止日期（未指定）"

            page.locator("#action-item-candidates-add").click()
            added_item = action_items.locator(".action-item").filter(
                has_text="原文：需要整理会议材料。"
            )
            added_item.wait_for()
            assert added_item.locator("[name='assignee']").input_value() == ""
            assert added_item.locator("[name='due_date']").input_value() == ""
            assert added_item.locator("[name='due_date']").locator("..").inner_text() == (
                "截止日期（未指定）"
            )
    finally:
        _stop_app(process)
