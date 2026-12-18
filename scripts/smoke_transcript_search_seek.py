"""在真实浏览器中验证经运行者确认授权的会议录音与既有字幕搜索定位。

运行前安装 browser-smoke 依赖，并使用已安装的 Playwright Chromium。必须提供真实会议
录音、与之对应的既有 SRT/VTT、搜索词、材料来源和使用授权说明，并通过
--attest-real-authorized-materials 确认材料身份及对应关系。脚本无法独立认证这些声明；
仓库内的 JFK 演讲及英文演示素材会被拒绝。

示例：
    uv run python scripts/smoke_transcript_search_seek.py \\
      --audio /path/to/authorized-meeting.wav \\
      --subtitles /path/to/existing-meeting.vtt \\
      --query '预算已经确认' \\
      --source-description '会议录音及字幕由某会议主办方提供' \\
      --permission-description '主办方书面许可用于本地功能验收' \\
      --attest-real-authorized-materials
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from smoke_transcript_search import (
    search_and_check_count,
    start_app,
    stop_app,
    unused_port,
    wait_for_server,
)

from meeting_transcript_studio.audio_quotes import probe_duration
from meeting_transcript_studio.subtitle_import import parse_subtitles

if TYPE_CHECKING:
    from playwright.sync_api import Page


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures"
DEFAULT_EVIDENCE_DIR = Path(os.environ.get("TMPDIR", tempfile.gettempdir())) / "transcript-search-seek-evidence"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def reject_repository_fixtures(audio_path: Path, subtitles_path: Path) -> None:
    candidates = [
        path
        for pattern in ("*.wav", "*.mp3", "*.m4a", "*.vtt", "*.srt")
        for path in FIXTURE_DIR.glob(pattern)
        if path.is_file()
    ]
    fixture_hashes = {sha256_file(path) for path in candidates}
    if sha256_file(audio_path) in fixture_hashes or sha256_file(subtitles_path) in fixture_hashes:
        raise ValueError(
            "BLOCKED：拒绝使用仓库固定素材作为真实会议证据。tests/fixtures 中的 JFK 演讲和英文演示录音、"
            "以及示例字幕都不是真实业务会议材料。"
        )


def validate_inputs(args: argparse.Namespace) -> tuple[Path, Path, list[dict[str, object]], float]:
    if not args.attest_real_authorized_materials:
        raise ValueError(
            "BLOCKED：不会生成真实会议验收证据。请提供真实会议录音、与其对应的既有 SRT/VTT，"
            "并确认自己有权使用这些材料后添加 --attest-real-authorized-materials。"
        )
    if args.audio is None or args.subtitles is None or not args.query.strip():
        raise ValueError(
            "BLOCKED：请同时提供 --audio、--subtitles 和非空 --query；"
            "仓库现有演讲/演示素材不构成真实会议验收。"
        )
    if not args.source_description.strip() or not args.permission_description.strip():
        raise ValueError(
            "BLOCKED：请填写可核实的材料来源说明和使用授权说明；脚本只记录运行者声明，无法独立认证。"
        )

    audio_path = args.audio.expanduser().resolve()
    subtitles_path = args.subtitles.expanduser().resolve()
    for label, path in (("录音", audio_path), ("字幕", subtitles_path)):
        if not path.is_file():
            raise ValueError(f"{label}文件不存在或不是普通文件：{path}")
        if path.stat().st_size == 0:
            raise ValueError(f"{label}文件为空：{path}")

    suffix = subtitles_path.suffix.lower().lstrip(".")
    if suffix not in {"srt", "vtt"}:
        raise ValueError("既有字幕文件必须使用 .srt 或 .vtt 扩展名。")
    reject_repository_fixtures(audio_path, subtitles_path)

    try:
        segments = parse_subtitles(subtitles_path.read_bytes(), suffix)
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"无法解析既有字幕：{error}") from error
    duration = probe_duration(audio_path)
    latest_caption_end = max(float(segment["end"]) for segment in segments)
    if latest_caption_end > duration + 0.1:
        raise ValueError(
            f"字幕末尾时间 {latest_caption_end:.3f}s 超过录音时长 {duration:.3f}s，"
            "请核实音频与字幕是否匹配。"
        )
    query = args.query.strip()
    if not any(query.casefold() in str(segment["text"]).casefold() for segment in segments):
        raise ValueError("搜索词未出现在提供的既有字幕正文中，请核对搜索词和字幕。")
    return audio_path, subtitles_path, segments, duration


def wait_for_transcript_and_audio(page: Page, expected_segments: int) -> None:
    page.wait_for_function(
        """expected => document.querySelectorAll('#segment-list .segment').length === expected
          && document.querySelector('#audio-player').readyState >= 1
          && document.querySelector('#audio-player').duration > 0""",
        arg=expected_segments,
        timeout=30_000,
    )


def write_record(
    data_dir: Path,
    audio_copy: Path,
    segments: list[dict[str, object]],
    duration: float,
    meeting_name: str,
) -> Path:
    data_dir.mkdir(parents=True)
    audio_name = f"audio-{uuid.uuid4().hex}{audio_copy.suffix.lower()}"
    stored_audio_path = data_dir / audio_name
    shutil.copyfile(audio_copy, stored_audio_path)
    record = {
        "segments": segments,
        "chapter_markers": [],
        # Prevent the page's normal topic-chapter initialization from generating
        # and persisting unrelated metadata during this read-only search check.
        "topic_chapters": [],
        "topic_chapters_generated": False,
        "speakers": list(
            dict.fromkeys(
                str(segment["speaker"])
                for segment in segments
                if segment.get("speaker")
            )
        ),
        "speaker_colors": {},
        "undo_segments": None,
        "undo_patches": None,
        "audio_source": audio_name,
        "audio_duration": duration,
        "meeting_name": meeting_name,
        "minutes_summary": "",
    }
    (data_dir / "transcript.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return stored_audio_path


def run_acceptance(
    args: argparse.Namespace,
    audio_path: Path,
    subtitles_path: Path,
    segments: list[dict[str, object]],
    duration: float,
) -> Path:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError(
            "缺少 Playwright，请先安装 browser-smoke 依赖；本脚本不会下载或安装浏览器。"
        ) from error

    evidence_root = args.evidence_dir.expanduser().resolve()
    run_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"-{uuid.uuid4().hex[:8]}"
    evidence_dir = evidence_root / run_name
    evidence_dir.mkdir(parents=True, exist_ok=False)
    original_hashes = {
        "audio_sha256": sha256_file(audio_path),
        "subtitles_sha256": sha256_file(subtitles_path),
    }
    port = unused_port()
    base_url = f"http://127.0.0.1:{port}"
    app = None
    hit: dict[str, object] | None = None
    actual_player_time: float | None = None
    transcript_hash_before = ""
    transcript_hash_after = ""
    stored_audio_hash_before = ""
    stored_audio_hash_after = ""
    transcript_record_hash_after = ""
    playback_verified = False

    with tempfile.TemporaryDirectory(
        prefix="transcript-search-seek-smoke-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        log_path = temp_dir / "server.log"
        copied_audio = temp_dir / f"source{audio_path.suffix.lower()}"
        shutil.copyfile(audio_path, copied_audio)
        if sha256_file(copied_audio) != original_hashes["audio_sha256"]:
            raise RuntimeError("录音临时副本校验失败，尚未启动浏览器验收。")
        stored_audio_path = write_record(
            data_dir, copied_audio, segments, duration, args.meeting_name or audio_path.stem
        )
        stored_audio_hash_before = sha256_file(stored_audio_path)
        if stored_audio_hash_before != original_hashes["audio_sha256"]:
            raise RuntimeError("会议数据中的音频副本与输入录音不一致。")
        record_path = data_dir / "transcript.json"
        original_record_hash = sha256_file(record_path)

        environment = os.environ.copy()
        environment["MTS_DATA_DIR"] = str(data_dir)
        browser_errors: list[str] = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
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
                wait_for_transcript_and_audio(page, len(segments))
                original_segments = page.evaluate("""async () => {
                    const response = await fetch('/api/transcript');
                    if (!response.ok) throw new Error(`读取原转录失败：HTTP ${response.status}`);
                    return (await response.json()).segments;
                }""")
                transcript_hash_before = sha256_json(original_segments)
                matches = search_and_check_count(page, base_url, args.query.strip())
                if not 0 <= args.result_index < len(matches):
                    raise AssertionError(f"搜索不到对应的真实转录片段：{args.query.strip()}")
                hit = matches[args.result_index]
                expected_start = float(hit["start"])
                segment_index = int(hit["segment_index"])
                player = page.locator("#audio-player")
                offset = player.evaluate("""(audio, target) => {
                    audio.pause();
                    const middle = audio.duration * 0.5;
                    const alternate = audio.duration * 0.8;
                    const start = Math.abs(middle - target) > 0.1 ? middle : alternate;
                    window.__transcriptSearchSeekOffset = null;
                    audio.addEventListener('seeked', () => {
                        window.__transcriptSearchSeekOffset = audio.currentTime;
                    }, { once: true });
                    audio.currentTime = start;
                    return start;
                }""", expected_start)
                page.wait_for_function(
                    "offset => window.__transcriptSearchSeekOffset !== null "
                    "&& Math.abs(window.__transcriptSearchSeekOffset - offset) < 0.05",
                    arg=offset,
                )
                player.evaluate("""audio => {
                    window.__transcriptSearchSeekTime = null;
                    audio.addEventListener('seeked', () => {
                        window.__transcriptSearchSeekTime = audio.currentTime;
                    }, { once: true });
                }""")
                page.locator("#search-results button[data-result-index]").nth(args.result_index).click()
                page.wait_for_function("window.__transcriptSearchSeekTime !== null")
                seeked_time = float(page.evaluate("window.__transcriptSearchSeekTime"))
                if abs(seeked_time - expected_start) > 0.05:
                    raise AssertionError(
                        f"播放器定位时间不符：实际 {seeked_time:.3f}s，预期 {expected_start:.3f}s。"
                    )
                page.wait_for_function(
                    "index => document.querySelector(`.segment[data-index=\"${index}\"]`)"
                    "?.classList.contains('is-targeted')",
                    arg=segment_index,
                )
                if not player.evaluate("audio => audio.paused"):
                    raise AssertionError("点击搜索结果后播放器自动播放，违反须由用户明确播放的要求。")
                actual_player_time = float(player.evaluate("audio => audio.currentTime"))
                if abs(actual_player_time - expected_start) > 0.05:
                    raise AssertionError(
                        f"播放器当前时间不符：实际 {actual_player_time:.3f}s，预期 {expected_start:.3f}s。"
                    )
                highlighted_text = page.locator(
                    f'.segment[data-index="{segment_index}"] .transcript-search-highlight'
                ).inner_text()
                if args.query.strip().casefold() not in highlighted_text.casefold():
                    raise AssertionError("目标转录段落没有突出显示搜索命中内容。")

                player.evaluate("audio => audio.play()")
                page.wait_for_function(
                    "!document.querySelector('#audio-player').paused "
                    "&& document.querySelector('#audio-player').currentTime > 0",
                )
                playback_verified = True
                player.evaluate("audio => audio.pause()")
                updated_segments = page.evaluate("""async () => {
                    const response = await fetch('/api/transcript');
                    if (!response.ok) throw new Error(`复核原转录失败：HTTP ${response.status}`);
                    return (await response.json()).segments;
                }""")
                transcript_hash_after = sha256_json(updated_segments)
                if updated_segments != original_segments:
                    raise AssertionError("搜索或定位改变了会议原转录内容。")
                if sha256_file(record_path) != original_record_hash:
                    raise AssertionError("搜索或定位改变了保存的会议原转录文件。")
                transcript_record_hash_after = sha256_file(record_path)
                stored_audio_hash_after = sha256_file(stored_audio_path)
                if stored_audio_hash_after != stored_audio_hash_before:
                    raise AssertionError("搜索或定位改变了会议数据中的源录音文件。")
                screenshot_path = evidence_dir / "search-result-seek-and-play.png"
                page.screenshot(path=str(screenshot_path), full_page=True)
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

    unchanged_hashes = {
        "audio_sha256": sha256_file(audio_path),
        "subtitles_sha256": sha256_file(subtitles_path),
    }
    if unchanged_hashes != original_hashes:
        raise RuntimeError("输入录音或字幕在 smoke 执行期间发生变化；拒绝输出通过证据。")
    if parse_subtitles(subtitles_path.read_bytes(), subtitles_path.suffix.lower().lstrip(".")) != segments:
        raise RuntimeError("既有字幕内容在 smoke 执行期间发生变化；拒绝输出通过证据。")
    if hit is None or actual_player_time is None:
        raise RuntimeError("浏览器验收没有完成搜索结果定位；不生成通过证据。")

    report = {
        "result": "browser_search_seek_passed",
        "source_description": args.source_description.strip(),
        "permission_description": args.permission_description.strip(),
        "source_identity_and_license": "operator_attested_not_independently_verified",
        "operator_attested_real_meeting": True,
        "meeting_name": args.meeting_name or audio_path.stem,
        "query": args.query.strip(),
        "selected_segment_index": int(hit["segment_index"]),
        "matched_segment_text": str(hit.get("text", "")),
        "expected_start_seconds": float(hit["start"]),
        "actual_player_time_seconds": actual_player_time,
        "player_paused_after_seek": True,
        "manual_playback_verified": playback_verified,
        "audio_duration_seconds": duration,
        "segment_count": len(segments),
        "inputs_unchanged": True,
        "input_audio_sha256_after": unchanged_hashes["audio_sha256"],
        "input_subtitles_sha256_after": unchanged_hashes["subtitles_sha256"],
        "stored_audio_sha256_before": stored_audio_hash_before,
        "stored_audio_sha256_after": stored_audio_hash_after,
        "transcript_record_sha256_before": original_record_hash,
        "transcript_record_sha256_after": transcript_record_hash_after,
        "transcript_sha256_before": transcript_hash_before,
        "transcript_sha256_after": transcript_hash_after,
        "transcript_unchanged": transcript_hash_before == transcript_hash_after,
        **original_hashes,
    }
    (evidence_dir / "acceptance.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return evidence_dir


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, help="真实会议源录音文件")
    parser.add_argument("--subtitles", type=Path, help="与该录音对应的既有 SRT 或 VTT")
    parser.add_argument("--query", default="", help="字幕中可搜索的原文词语或短语")
    parser.add_argument("--meeting-name", default="", help="验收记录显示的会议名称")
    parser.add_argument("--source-description", default="", help="会议录音及字幕的明确来源说明")
    parser.add_argument("--permission-description", default="", help="使用录音和字幕的明确授权说明")
    parser.add_argument("--result-index", type=int, default=0, help="要点击验证的搜索命中序号")
    parser.add_argument(
        "--attest-real-authorized-materials",
        action="store_true",
        help="声明录音为真实会议、字幕与其对应，且你有权使用两者；脚本无法独立认证此声明",
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=DEFAULT_EVIDENCE_DIR,
        help="截图、日志和验收摘要输出目录",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        if args.result_index < 0:
            raise ValueError("--result-index 不能为负数。")
        audio_path, subtitles_path, segments, duration = validate_inputs(args)
        evidence_dir = run_acceptance(args, audio_path, subtitles_path, segments, duration)
    except (OSError, RuntimeError, ValueError, AssertionError) as error:
        print(f"未通过：{error}", file=sys.stderr)
        return 2

    print(
        "浏览器搜索、定位及手动播放检查通过；材料真实性/授权由运行者声明，脚本未独立核验。\n"
        f"证据：{evidence_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
