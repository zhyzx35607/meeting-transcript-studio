"""验证筛选字幕下载在一次 HTTP 503 后可从页面重试并下载 SRT 与 WebVTT。"""

from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from smoke_meeting_filtered_subtitles import parse_subtitles, wait_for_segments
from smoke_meeting_transcript_quotes import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "filtered_subtitles" / "transcript.json"
SPEAKER = "主持人"
FILTERED_INDICES = [0, 2, 5]
EXPECTED_503_CONSOLE_ERROR = (
    "console.error: Failed to load resource: the server responded with a status of 503 "
    "(Service Unavailable)"
)


class ProxyState:
    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.events: list[dict[str, Any]] = []
        self.failed_export = False
        self.lock = threading.Lock()

    def record(self, event: dict[str, Any]) -> None:
        line = json.dumps(event, ensure_ascii=False)
        with self.lock:
            self.events.append(event)
            with self.log_path.open("a", encoding="utf-8") as log_file:
                log_file.write(line + "\n")

    def fail_first_export(self, path: str) -> bool:
        if path != "/api/export":
            return False
        with self.lock:
            if self.failed_export:
                return False
            self.failed_export = True
            return True


def proxy_handler(upstream_port: int, state: ProxyState) -> type[BaseHTTPRequestHandler]:
    class LocalProxyHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            self.forward_request()

        def do_POST(self) -> None:
            self.forward_request()

        def do_HEAD(self) -> None:
            self.forward_request()

        def log_message(self, format_string: str, *args: object) -> None:
            del format_string, args

        def forward_request(self) -> None:
            request_path = urlsplit(self.path).path
            content_length = int(self.headers.get("Content-Length", "0"))
            request_body = self.rfile.read(content_length) if content_length else b""
            try:
                parsed_body = json.loads(request_body) if request_body else None
            except (json.JSONDecodeError, UnicodeDecodeError):
                parsed_body = None

            if self.command == "POST" and state.fail_first_export(request_path):
                response_body = json.dumps(
                    {"error": "模拟字幕下载失败，请重试。"}, ensure_ascii=False
                ).encode("utf-8")
                self.send_response(503)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(response_body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(response_body)
                state.record(
                    {
                        "method": self.command,
                        "path": request_path,
                        "status": 503,
                        "body": parsed_body,
                    }
                )
                self.close_connection = True
                return

            headers = {
                name: value
                for name, value in self.headers.items()
                if name.lower() not in {"connection", "host", "proxy-connection"}
            }
            headers["Host"] = f"127.0.0.1:{upstream_port}"
            connection = http.client.HTTPConnection("127.0.0.1", upstream_port, timeout=30)
            try:
                connection.request(self.command, self.path, body=request_body, headers=headers)
                response = connection.getresponse()
                response_body = response.read()
                self.send_response(response.status, response.reason)
                for name, value in response.getheaders():
                    if name.lower() not in {
                        "connection",
                        "content-length",
                        "keep-alive",
                        "proxy-authenticate",
                        "proxy-authorization",
                        "te",
                        "trailer",
                        "transfer-encoding",
                        "upgrade",
                    }:
                        self.send_header(name, value)
                self.send_header("Content-Length", str(len(response_body)))
                self.send_header("Connection", "close")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(response_body)
                state.record(
                    {
                        "method": self.command,
                        "path": request_path,
                        "status": response.status,
                        "body": parsed_body,
                    }
                )
            except OSError as error:
                response_body = json.dumps({"error": f"本地代理无法连接应用：{error}"}).encode()
                self.send_response(502)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(response_body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(response_body)
                state.record(
                    {
                        "method": self.command,
                        "path": request_path,
                        "status": 502,
                        "body": parsed_body,
                    }
                )
            finally:
                connection.close()
                self.close_connection = True

    return LocalProxyHandler


def save_sample_transcript(base_url: str, sample: dict[str, Any]) -> None:
    payload = {"segments": sample["segments"], "speakers": sample["speakers"]}
    request = urllib.request.Request(
        f"{base_url}/api/transcript/save",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        assert response.status == 200, f"保存合成转写失败：HTTP {response.status}"


def expected_cues(segments: list[dict[str, Any]]) -> list[tuple[int, int, str]]:
    return [
        (
            round(float(segments[index]["start"]) * 1000),
            round(float(segments[index]["end"]) * 1000),
            f"{segments[index]['speaker']}：{segments[index]['text']}",
        )
        for index in FILTERED_INDICES
    ]


def save_and_check_download(
    page: Page,
    output_dir: Path,
    format_name: str,
    segments: list[dict[str, Any]],
    *,
    retry: bool = False,
) -> tuple[Path, str]:
    control = page.locator("#speaker-export-retry" if retry else "#speaker-export")
    with page.expect_download() as download_event:
        control.click()
    download = download_event.value
    assert download.suggested_filename.endswith(f".{format_name}"), (
        f"下载文件扩展名错误：{download.suggested_filename!r}"
    )
    path = output_dir / f"主持人筛选-重试下载.{format_name}"
    download.save_as(path)
    actual = parse_subtitles(path, format_name)
    expected = expected_cues(segments)
    assert actual == expected, f"{path.name} 的片段、正文或毫秒时间戳不符：{actual!r}"
    return path, download.suggested_filename


def check_transcript_meeting(page: Page) -> dict[str, Any]:
    result = page.evaluate(
        "async () => (await (await fetch('/api/transcript')).json())"
    )
    assert isinstance(result, dict) and isinstance(result.get("segments"), list), (
        "当前会议记录状态无效。"
    )
    assert result["segments"], "重试后当前会议记录变成空内容。"
    assert isinstance(result.get("meeting_id"), str) and result["meeting_id"], (
        "当前会议缺少有效 ID。"
    )
    return result


def comparable_segments(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for segment in segments:
        item = dict(segment)
        if item.get("speaker") is None:
            item["speaker"] = ""
        item.setdefault("translation", "")
        item.setdefault("translation_language", "")
        normalized.append(item)
    return normalized


def run() -> Path:
    tmpdir_value = os.environ.get("TMPDIR")
    if not tmpdir_value:
        raise RuntimeError("请先将 TMPDIR 设置为临时工作目录。")
    tmpdir = Path(tmpdir_value).resolve()
    tmpdir.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先安装 browser-smoke 依赖；本脚本不会安装依赖或浏览器。"
        ) from error

    sample = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    segments = sample["segments"]
    output_dir = Path(tempfile.mkdtemp(prefix="meeting-subtitle-retry-smoke-", dir=tmpdir))
    print(f"截图、下载和日志目录：{output_dir}", flush=True)
    browser_errors: list[str] = []
    response_errors: list[dict[str, Any]] = []
    download_events: list[str] = []
    data_dir = output_dir / "meeting-data"
    data_dir.mkdir()
    environment = os.environ.copy()
    environment["MTS_DATA_DIR"] = str(data_dir)
    environment["PYTHONUNBUFFERED"] = "1"
    app_port = unused_port()
    proxy_port = unused_port()
    app_url = f"http://127.0.0.1:{app_port}"
    proxy_url = f"http://127.0.0.1:{proxy_port}"
    server_log = output_dir / "server.log"
    proxy_state = ProxyState(output_dir / "proxy.log")
    process, log_file = start_app(app_port, environment, server_log)
    proxy_server: ThreadingHTTPServer | None = None
    proxy_thread: threading.Thread | None = None

    try:
        wait_for_server(process, app_url, server_log)
        save_sample_transcript(app_url, sample)
        proxy_server = ThreadingHTTPServer(
            ("127.0.0.1", proxy_port), proxy_handler(app_port, proxy_state)
        )
        proxy_thread = threading.Thread(target=proxy_server.serve_forever, daemon=True)
        proxy_thread.start()

        with sync_playwright() as playwright:
            executable = Path(playwright.chromium.executable_path)
            if not executable.is_file():
                raise RuntimeError(
                    f"找不到已安装的 Chromium：{executable}；"
                    "请检查 PLAYWRIGHT_BROWSERS_PATH，本脚本不会下载浏览器。"
                )
            browser = playwright.chromium.launch(headless=True)
            try:
                page: Page = browser.new_page(
                    accept_downloads=True, viewport={"width": 1440, "height": 1000}
                )
                page.set_default_timeout(30_000)
                page.on(
                    "console",
                    lambda message: browser_errors.append(f"console.error: {message.text}")
                    if message.type == "error"
                    else None,
                )
                page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
                page.on("download", lambda download: download_events.append(download.suggested_filename))
                page.on(
                    "response",
                    lambda response: response_errors.append(
                        {"status": response.status, "url": response.url}
                    )
                    if response.status >= 500
                    else None,
                )
                page.goto(proxy_url, wait_until="networkidle")
                wait_for_segments(page, list(range(len(segments))))
                page.locator("#speaker-filter").select_option(f"speaker:{SPEAKER}")
                page.locator("#speaker-export-format").select_option("srt")
                wait_for_segments(page, FILTERED_INDICES)
                assert page.locator("#speaker-export").is_enabled(), "筛选字幕下载控件未启用。"
                original_meeting = check_transcript_meeting(page)

                with page.expect_response(
                    lambda response: response.url.endswith("/api/export")
                    and response.request.method == "POST"
                    and response.status == 503
                ) as failed_export_event:
                    page.locator("#speaker-export").click()
                failed_export_response = failed_export_event.value
                assert failed_export_response.status == 503, "首次 SRT 导出没有收到预期的 HTTP 503。"
                assert failed_export_response.json() == {"error": "模拟字幕下载失败，请重试。"}, (
                    "首次 SRT 导出没有收到本地故障代理的预期错误响应。"
                )
                retry_button = page.locator("#speaker-export-status #speaker-export-retry")
                retry_button.wait_for(state="visible")
                assert page.locator("#speaker-export-status").evaluate(
                    "element => element.classList.contains('error')"
                ), "SRT 下载失败后，状态区域未标记为错误。"
                assert not download_events, (
                    f"首次 SRT 导出失败后不应触发浏览器下载：{download_events!r}"
                )
                assert page.locator("#speaker-filter").input_value() == f"speaker:{SPEAKER}"
                assert page.locator("#speaker-export-format").input_value() == "srt"
                page.screenshot(path=str(output_dir / "下载失败-重试可用.png"), full_page=True)

                srt_path, srt_suggested_filename = save_and_check_download(
                    page, output_dir, "srt", segments, retry=True
                )
                assert download_events == [srt_suggested_filename], (
                    f"SRT 重试应只触发一次下载：{download_events!r}"
                )
                assert page.locator("#speaker-filter").input_value() == f"speaker:{SPEAKER}"
                assert page.locator("#speaker-export-format").input_value() == "srt"
                page.wait_for_function(
                    "document.querySelector('#speaker-export-status-message').textContent.includes('已导出')"
                )
                assert not retry_button.is_visible(), "成功后仍显示下载重试控件。"
                page.screenshot(path=str(output_dir / "SRT-重试恢复.png"), full_page=True)

                page.locator("#speaker-export-format").select_option("vtt")
                with page.expect_response(
                    lambda response: response.url.endswith("/api/export")
                    and response.request.method == "POST"
                    and response.status == 200
                ):
                    vtt_path, vtt_suggested_filename = save_and_check_download(
                        page, output_dir, "vtt", segments
                    )
                assert download_events == [srt_suggested_filename, vtt_suggested_filename], (
                    f"SRT 重试和 WebVTT 下载事件顺序不符：{download_events!r}"
                )
                assert page.locator("#speaker-filter").input_value() == f"speaker:{SPEAKER}"
                assert page.locator("#speaker-export-format").input_value() == "vtt"

                recovered_meeting = check_transcript_meeting(page)
                assert recovered_meeting["meeting_id"] == original_meeting["meeting_id"], (
                    "导出重试期间切换了当前会议。"
                )
                assert comparable_segments(recovered_meeting["segments"]) == comparable_segments(
                    original_meeting["segments"]
                ), (
                    "导出重试期间修改了当前会议记录。"
                )
                assert browser_errors == [EXPECTED_503_CONSOLE_ERROR], (
                    "浏览器运行期间出现非预期错误：\n" + "\n".join(browser_errors)
                )
                assert response_errors == [
                    {"status": 503, "url": f"{proxy_url}/api/export"}
                ], f"浏览器收到非预期的服务端错误：{response_errors!r}"
                assert srt_path.is_file() and vtt_path.is_file()
            finally:
                browser.close()
    finally:
        (output_dir / "browser-errors.json").write_text(
            json.dumps(
                {"console_or_page_errors": browser_errors, "http_5xx_responses": response_errors},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        if proxy_server is not None:
            proxy_server.shutdown()
            proxy_server.server_close()
        if proxy_thread is not None:
            proxy_thread.join(timeout=5)
        stop_app(process, log_file)

    export_events = [
        event
        for event in proxy_state.events
        if event["method"] == "POST" and event["path"] == "/api/export"
    ]
    assert [event["status"] for event in export_events] == [503, 200, 200], (
        f"筛选字幕请求顺序或 HTTP 状态不符：{export_events!r}"
    )
    assert [event["body"].get("format") for event in export_events] == ["srt", "srt", "vtt"], (
        f"重试没有保留 SRT 格式，或 WebVTT 请求格式错误：{export_events!r}"
    )
    assert all(event["body"].get("speaker") == SPEAKER for event in export_events), (
        f"重试没有保留主持人筛选条件：{export_events!r}"
    )
    transcription_posts = [
        event
        for event in proxy_state.events
        if event["method"] == "POST"
        and event["path"] in {"/api/transcribe", "/api/transcription/retry"}
    ]
    assert not transcription_posts, f"字幕测试意外提交了转写任务：{transcription_posts!r}"
    print(
        "真实 Chromium 字幕重试冒烟通过：一次 503 后 SRT 重试成功，筛选 WebVTT 也已下载核对。"
    )
    return output_dir


if __name__ == "__main__":
    run()
