"""使用真实 Chromium 验证筛选字幕、完整字幕与关键词引用下载。"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import tempfile
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any

from smoke_meeting_transcript_quotes import start_app, stop_app, unused_port, wait_for_server

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "filtered_subtitles" / "transcript.json"


def parse_timestamp(value: str, separator: str) -> int:
    match = re.fullmatch(r"(\d{2,}):([0-5]\d):([0-5]\d)([,.])(\d{3})", value)
    assert match and match[4] == separator, f"字幕时间戳格式错误：{value!r}"
    hours, minutes, seconds, _, milliseconds = match.groups()
    return ((int(hours) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(milliseconds)


def parse_subtitles(path: Path, format_name: str) -> list[tuple[int, int, str]]:
    content = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()
    if format_name == "vtt":
        assert content.startswith("WEBVTT\n\n"), f"WebVTT 缺少文件头：{path}"
        content = content.removeprefix("WEBVTT\n\n")
    cues = []
    for number, block in enumerate(content.split("\n\n"), start=1):
        lines = block.splitlines()
        if format_name == "srt":
            assert lines.pop(0) == str(number), f"SRT 编号没有从 1 连续递增：{path} 第 {number} 段"
        assert len(lines) >= 2, f"字幕缺少时间戳或正文：{path} 第 {number} 段"
        timestamps = lines.pop(0).split(" --> ")
        assert len(timestamps) == 2, f"字幕时间范围格式错误：{path} 第 {number} 段"
        separator = "," if format_name == "srt" else "."
        cues.append((
            parse_timestamp(timestamps[0], separator),
            parse_timestamp(timestamps[1], separator),
            "\n".join(lines),
        ))
    return cues


def wait_for_segments(page: Page, indices: list[int]) -> None:
    page.wait_for_function(
        "expected => JSON.stringify([...document.querySelectorAll("
        "'#segment-list .segment:not([hidden])')].map(row => Number(row.dataset.index)))"
        " === JSON.stringify(expected)",
        arg=indices,
    )


def download_subtitles(
    page: Page,
    output_dir: Path,
    label: str,
    segments: list[dict[str, Any]],
    indices: list[int],
    *,
    full: bool = False,
) -> None:
    expected = [
        (
            round(float(segments[index]["start"]) * 1000),
            round(float(segments[index]["end"]) * 1000),
            (f"{segments[index]['speaker']}：" if segments[index].get("speaker") else "")
            + segments[index]["text"],
        )
        for index in indices
    ]
    for format_name in ("srt", "vtt"):
        if not full:
            page.locator("#speaker-export-format").select_option(format_name)
        selector = f"#export-{format_name}" if full else "#speaker-export"
        with page.expect_download() as download_event:
            page.locator(selector).click()
        download = download_event.value
        assert download.suggested_filename.endswith(f".{format_name}"), "下载的字幕扩展名不符。"
        path = output_dir / f"{label}.{format_name}"
        download.save_as(path)
        actual = parse_subtitles(path, format_name)
        assert actual == expected, f"{path.name} 的正文、发言人、顺序或原始时间戳不符：{actual!r}"


def check_quote_download(
    page: Page, output_dir: Path, segments: list[dict[str, Any]], indices: list[int]
) -> None:
    def quote_time(value: float) -> str:
        seconds = int(value)
        return f"{seconds // 60:02}:{seconds % 60:02}"

    expected = "\n".join(
        f"[{quote_time(segments[index]['start'])}–{quote_time(segments[index]['end'])}] "
        f"{segments[index].get('speaker') or '未标注'}：{segments[index]['text']}"
        for index in indices
    )
    for index in reversed(indices):
        page.locator(f'#search-results [data-quote-select="{index}"]').check()
    page.wait_for_function(
        "expected => document.querySelector('#quote-preview').value === expected", arg=expected
    )
    with page.expect_download() as download_event:
        page.locator("#quote-download").click()
    path = output_dir / "关键词引用.txt"
    download_event.value.save_as(path)
    assert path.read_text(encoding="utf-8") == expected, "关键词引用下载未保持原片段顺序。"


def run() -> Path:
    tmpdir_value = os.environ.get("TMPDIR")
    if not tmpdir_value:
        raise RuntimeError("请先将 TMPDIR 设置为临时工作目录。")
    tmpdir = Path(tmpdir_value).resolve()
    tmpdir.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先安装 browser-smoke 依赖；本脚本不会安装依赖或浏览器。"
        ) from error

    sample = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    segments = sample["segments"]
    output_dir = Path(tempfile.mkdtemp(prefix="meeting-filtered-subtitles-smoke-", dir=tmpdir))
    print(f"截图、下载和日志目录：{output_dir}", flush=True)
    browser_errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="meeting-filtered-subtitles-data-", dir=tmpdir) as temporary:
        data_dir = Path(temporary) / "meeting-data"
        data_dir.mkdir()
        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        environment["PYTHONUNBUFFERED"] = "1"
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = output_dir / "server.log"
        process, log_file = start_app(port, environment, log_path)
        try:
            wait_for_server(process, base_url, log_path)
            request = urllib.request.Request(
                f"{base_url}/api/transcript/save",
                data=json.dumps(
                    {"segments": segments, "speakers": sample["speakers"]}, ensure_ascii=False
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                assert response.status == 200, f"加载样例失败：HTTP {response.status}"

            with sync_playwright() as playwright:
                executable = Path(playwright.chromium.executable_path)
                if not executable.is_file():
                    raise RuntimeError(
                        f"找不到已安装的 Chromium：{executable}；"
                        "请检查 PLAYWRIGHT_BROWSERS_PATH，本脚本不会下载浏览器。"
                    )
                browser = playwright.chromium.launch(headless=True)
                try:
                    page = browser.new_page(accept_downloads=True, viewport={"width": 1440, "height": 1000})
                    page.set_default_timeout(30_000)
                    page.on(
                        "console",
                        lambda message: browser_errors.append(f"console.error: {message.text}")
                        if message.type == "error" else None,
                    )
                    page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
                    page.on(
                        "response",
                        lambda response: browser_errors.append(f"HTTP {response.status}: {response.url}")
                        if response.status >= 500 else None,
                    )
                    page.goto(base_url, wait_until="networkidle")
                    wait_for_segments(page, list(range(len(segments))))

                    page.locator("#speaker-filter").select_option("speaker:主持人")
                    wait_for_segments(page, [0, 2, 5])
                    download_subtitles(page, output_dir, "主持人筛选", segments, [0, 2, 5])
                    page.screenshot(path=str(output_dir / "主持人筛选.png"), full_page=True)

                    page.locator("#speaker-filter").select_option("all")
                    page.locator("#search-input").fill("预算")
                    wait_for_segments(page, [0, 1, 2, 5])
                    download_subtitles(page, output_dir, "关键词筛选", segments, [0, 1, 2, 5])
                    check_quote_download(page, output_dir, segments, [0, 1, 2, 5])
                    page.screenshot(path=str(output_dir / "关键词与引用.png"), full_page=True)

                    page.locator("#search-input").fill("")
                    page.locator("#time-range-start").fill("120")
                    page.locator("#time-range-end").fill("490")
                    wait_for_segments(page, [2, 3, 4, 5])
                    download_subtitles(page, output_dir, "仅时间范围", segments, [2, 3, 4, 5])

                    page.locator("#speaker-filter").select_option("speaker:主持人")
                    page.locator("#search-input").fill("预算")
                    wait_for_segments(page, [2, 5])
                    download_subtitles(page, output_dir, "组合筛选", segments, [2, 5])
                    page.screenshot(path=str(output_dir / "组合筛选.png"), full_page=True)

                    page.locator("#search-input").fill("")
                    page.locator("#time-range-start").fill("")
                    page.locator("#time-range-end").fill("")
                    page.locator("#speaker-filter").select_option("unlabeled")
                    wait_for_segments(page, [3])
                    download_subtitles(page, output_dir, "未标注筛选", segments, [3])

                    page.locator("#search-input").fill("不存在的合成关键词")
                    wait_for_segments(page, [])
                    for format_name in ("srt", "vtt"):
                        page.locator("#speaker-export-format").select_option(format_name)
                        try:
                            with page.expect_download(timeout=1000):
                                page.locator("#speaker-export").click()
                        except PlaywrightTimeoutError:
                            pass
                        else:
                            raise AssertionError("空筛选结果不应触发下载。")
                        status = page.locator("#speaker-export-status")
                        assert status.inner_text() == (
                            "没有找到符合筛选条件的转写片段，请检查关键词和筛选条件后重试"
                        ), "空结果缺少可理解的错误提示。"
                        assert "error" in (status.get_attribute("class") or "").split()
                    page.screenshot(path=str(output_dir / "空结果无下载.png"), full_page=True)

                    page.locator("#search-input").fill("")
                    page.locator("#speaker-filter").select_option("all")
                    wait_for_segments(page, list(range(len(segments))))
                    assert page.locator("#speaker-export").is_disabled(), "清除筛选后应使用完整字幕入口。"
                    download_subtitles(
                        page, output_dir, "清除筛选后的完整字幕", segments,
                        list(range(len(segments))), full=True,
                    )
                    page.screenshot(path=str(output_dir / "清除筛选后的完整字幕.png"), full_page=True)
                    assert not browser_errors, "浏览器出现错误：\n" + "\n".join(browser_errors)
                except Exception:
                    with contextlib.suppress(Exception):
                        page.screenshot(path=str(output_dir / "失败.png"), full_page=True)
                    raise
                finally:
                    browser.close()
        finally:
            (output_dir / "browser-errors.json").write_text(
                json.dumps(browser_errors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            stop_app(process, log_file)
    print("真实 Chromium 冒烟通过：筛选字幕连续编号、原始时间戳、完整字幕与关键词引用均已验证。")
    return output_dir


def main() -> int:
    parser = argparse.ArgumentParser(
        add_help=False,
        usage=argparse.SUPPRESS,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "用法：python scripts/smoke_meeting_filtered_subtitles.py [选项]\n\n"
            "启动真实本地服务与 Chromium，加载合成会议并检查实际 SRT、WebVTT 和引用下载。\n"
            "请先安装 browser-smoke 依赖并设置 TMPDIR；可用 PLAYWRIGHT_BROWSERS_PATH 指定已有浏览器。\n"
            "截图、下载和日志保留于 TMPDIR，本脚本不运行语音识别、不下载模型或浏览器。"
        ),
    )
    parser.add_argument_group("选项").add_argument(
        "-h", "--help", action="help", help="显示此帮助并退出"
    )
    parser.parse_args()
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
