"""用真实浏览器验证会议转录校对、持久化、搜索和 Markdown 下载。

运行：PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright uv run --locked python scripts/smoke_transcript_corrections.py
脚本使用本地示例会议和临时数据目录，不访问外部服务或语音识别模型。
截图和 Markdown 下载会保留在 ``$TMPDIR/transcript-corrections-smoke-artifacts``。
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import BinaryIO

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_TEXT = "请由项目组确认百川引擎的上线时间。"
CORRECTED_TEXT = "请由项目组确认星河引擎的上线时间。"
SECOND_TEXT = "周宁负责整理发布清单。"
SAMPLE_SEGMENTS = [
    {
        "start": 3.25,
        "end": 6.5,
        "text": ORIGINAL_TEXT,
        "speaker": "林然",
        "translation": "请确认百川引擎的发布时间。",
        "translation_language": "en",
    },
    {"start": 8.0, "end": 10.75, "text": SECOND_TEXT, "speaker": "周宁"},
]


def unused_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_app(
    port: int,
    environment: dict[str, str],
    log_path: Path,
) -> tuple[subprocess.Popen[bytes], BinaryIO]:
    command = [
        sys.executable,
        "-B",
        "-m",
        "meeting_transcript_studio.cli",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    log_file = log_path.open("ab")
    try:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=environment,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    except Exception:
        log_file.close()
        raise
    return process, log_file


def stop_app(process: subprocess.Popen[bytes], log_file: BinaryIO) -> None:
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    finally:
        log_file.close()


def wait_for_server(process: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"网页服务意外退出，服务日志：\n{log}")
        try:
            with urllib.request.urlopen(base_url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("等待网页服务启动超时。")


def get_json(base_url: str, path: str) -> dict[str, object]:
    with urllib.request.urlopen(f"{base_url}{path}", timeout=10) as response:
        assert response.status == 200
        return json.loads(response.read())


def post_json(base_url: str, path: str, payload: dict[str, object]) -> dict[str, object]:
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        assert response.status == 200
        return json.loads(response.read())


def assert_metadata_unchanged(
    before: list[dict[str, object]], after: list[dict[str, object]]
) -> None:
    assert len(after) == len(before), "校对改变了片段数量"
    assert [segment["text"] for segment in after] == [CORRECTED_TEXT, SECOND_TEXT]
    after_metadata = [
        (
            segment["start"],
            segment["end"],
            segment.get("speaker"),
            segment.get("translation", ""),
            segment.get("translation_language", ""),
        )
        for segment in after
    ]
    before_metadata = [
        (
            segment["start"],
            segment["end"],
            segment.get("speaker"),
            segment.get("translation", ""),
            segment.get("translation_language", ""),
        )
        for segment in before
    ]
    assert after_metadata == before_metadata, (
        "校对改变了片段顺序、时间戳、说话人或译文信息："
        f"{before_metadata!r} -> {after_metadata!r}"
    )


def check_browser(
    page: Page,
    console_errors: list[str],
    page_errors: list[str],
    http_errors: list[str],
) -> None:
    assert not console_errors, f"浏览器控制台出现错误：{console_errors}"
    assert not page_errors, f"页面脚本出现异常：{page_errors}"
    assert not http_errors, f"浏览器请求出现失败响应：{http_errors}"


def run() -> Path:
    tmpdir_value = os.environ.get("TMPDIR")
    if not tmpdir_value:
        raise RuntimeError("请先将 TMPDIR 设置为临时工作目录。")
    tmpdir = Path(tmpdir_value).resolve()
    tmpdir.mkdir(parents=True, exist_ok=True)
    artifacts_dir = tmpdir / "transcript-corrections-smoke-artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(
        prefix="transcript-corrections-data-", dir=tmpdir
    ) as temporary:
        temporary_path = Path(temporary)
        data_dir = temporary_path / "meeting-data"
        data_dir.mkdir()
        (data_dir / "transcript.json").write_text(
            json.dumps(
                {
                    "meeting_name": "校对冒烟示例会议",
                    "meeting_date": "2026-12-17",
                    "segments": SAMPLE_SEGMENTS,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["MTS_MODEL_CACHE"] = str(temporary_path / "models")
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = temporary_path / "server.log"
        process, log_file = start_app(port, environment, log_path)
        try:
            wait_for_server(process, base_url, log_path)
            before = get_json(base_url, "/api/transcript")["segments"]
            assert before == SAMPLE_SEGMENTS

            console_errors: list[str] = []
            page_errors: list[str] = []
            http_errors: list[str] = []
            expected_failure_console_errors: list[str] = []
            expected_failure_responses: list[tuple[int, str]] = []
            expected_failure_active = {"value": False}

            def record_console_error(message: object) -> None:
                if message.type != "error":
                    return
                if expected_failure_active["value"]:
                    expected_failure_console_errors.append(message.text)
                else:
                    console_errors.append(message.text)

            def record_response(response: object) -> None:
                if response.status < 400:
                    return
                if (
                    expected_failure_active["value"]
                    and response.status == 400
                    and response.url == f"{base_url}/api/transcript/save"
                ):
                    expected_failure_responses.append((response.status, response.url))
                else:
                    http_errors.append(f"HTTP {response.status}: {response.url}")

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1100})
                page.on("console", record_console_error)
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.on("response", record_response)
                page.goto(base_url, wait_until="networkidle")
                page.locator("#segment-list .segment").nth(0).wait_for()
                assert page.locator("#segment-list .segment").count() == 2

                first_segment = page.locator("#segment-list .segment").nth(0)
                first_segment.get_by_role("button", name="校对").click()
                editor = first_segment.locator(".segment-editor")
                editor.fill("取消时不应保存的草稿")
                first_segment.get_by_role("button", name="取消").click()
                assert first_segment.locator(".segment-text").inner_text() == ORIGINAL_TEXT
                assert get_json(base_url, "/api/transcript")["segments"] == SAMPLE_SEGMENTS
                page.reload(wait_until="networkidle")
                first_segment = page.locator("#segment-list .segment").nth(0)
                assert first_segment.locator(".segment-editor").count() == 0
                assert first_segment.locator(".segment-text").inner_text() == ORIGINAL_TEXT

                first_segment.get_by_role("button", name="校对").click()
                first_segment.locator(".segment-editor").fill("刷新后可恢复的草稿")
                page.reload(wait_until="networkidle")
                first_segment = page.locator("#segment-list .segment").nth(0)
                assert first_segment.locator(".segment-editor").input_value() == "刷新后可恢复的草稿"
                assert get_json(base_url, "/api/transcript")["segments"] == SAMPLE_SEGMENTS
                first_segment.get_by_role("button", name="取消").click()
                assert first_segment.locator(".segment-text").inner_text() == ORIGINAL_TEXT
                page.reload(wait_until="networkidle")
                first_segment = page.locator("#segment-list .segment").nth(0)
                assert first_segment.locator(".segment-editor").count() == 0
                assert first_segment.locator(".segment-text").inner_text() == ORIGINAL_TEXT

                first_segment = page.locator("#segment-list .segment").nth(0)
                first_segment.get_by_role("button", name="校对").click()
                editor = first_segment.locator(".segment-editor")
                editor.fill("保存失败时保留的草稿")
                failed_save_route = "**/api/transcript/save"
                page.route(
                    failed_save_route,
                    lambda route: route.fulfill(
                        status=400,
                        content_type="application/json",
                        body=json.dumps({"detail": "模拟保存失败"}, ensure_ascii=False),
                    ),
                )
                expected_failure_active["value"] = True
                first_segment.get_by_role("button", name="保存").click()
                first_segment.locator(".segment-save-error[role=alert]").wait_for()
                expected_failure_active["value"] = False
                assert expected_failure_responses == [
                    (400, f"{base_url}/api/transcript/save")
                ], f"预期保存失败场景应产生一次转录保存 HTTP 400：{expected_failure_responses}"
                assert len(expected_failure_console_errors) == 1 and "400" in (
                    expected_failure_console_errors[0]
                ), (
                    "预期保存失败场景应产生一条对应的浏览器资源错误："
                    f"{expected_failure_console_errors}"
                )
                assert editor.input_value() == "保存失败时保留的草稿"
                assert first_segment.locator(".segment-text").count() == 0
                assert get_json(base_url, "/api/transcript")["segments"] == SAMPLE_SEGMENTS
                page.unroute(failed_save_route)

                editor.fill(CORRECTED_TEXT)
                first_segment.get_by_role("button", name="保存").click()
                page.get_by_text("段落文字已保存。", exact=True).wait_for()
                first_segment.locator(".segment-text").get_by_text(CORRECTED_TEXT).wait_for()
                corrected = get_json(base_url, "/api/transcript")["segments"]
                assert_metadata_unchanged(before, corrected)

                page.reload(wait_until="networkidle")
                first_segment = page.locator("#segment-list .segment").nth(0)
                first_segment.locator(".segment-text").get_by_text(CORRECTED_TEXT).wait_for()
                assert page.locator("#segment-list .segment").nth(1).locator(
                    ".segment-text"
                ).inner_text() == SECOND_TEXT
                page.locator("#search-input").fill("星河引擎")
                page.get_by_text("1 处", exact=True).wait_for()
                assert page.locator("#search-results button[data-result-index]").count() == 1
                search = post_json(base_url, "/api/search", {"query": "星河引擎"})
                assert search["count"] == 1
                assert search["results"][0]["text"] == CORRECTED_TEXT
                assert post_json(base_url, "/api/search", {"query": "百川引擎"})["count"] == 0

                download_path = artifacts_dir / "校对后会议记录.md"
                with page.expect_download() as download_info:
                    page.locator("#export-markdown").click()
                download_info.value.save_as(download_path)
                markdown = download_path.read_text(encoding="utf-8")
                assert "星河引擎" in markdown and "百川引擎" not in markdown
                assert "林然：请由项目组确认星河引擎的上线时间。" in markdown
                assert "周宁：周宁负责整理发布清单。" in markdown
                assert "00:00:03:250–00:00:06:500" in markdown
                assert "00:00:08:000–00:00:10:750" in markdown

                screenshot_path = artifacts_dir / "校对后会议详情.png"
                page.screenshot(path=str(screenshot_path), full_page=True)
                check_browser(page, console_errors, page_errors, http_errors)
                browser.close()

            after_restart = get_json(base_url, "/api/transcript")["segments"]
            assert_metadata_unchanged(before, after_restart)
            print("真实浏览器校对冒烟通过：取消、保存失败、保存、刷新、搜索和 Markdown 下载均已验证。")
            print(f"截图：{screenshot_path}")
            print(f"导出：{download_path}")
            return artifacts_dir
        finally:
            stop_app(process, log_file)


if __name__ == "__main__":
    run()
