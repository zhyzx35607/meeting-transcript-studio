"""Audio probing and M4A excerpt generation for transcript segments."""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path

MAX_QUOTE_PADDING_SECONDS = 5.0


class AudioQuoteError(ValueError):
    """Raised when a source cannot be mapped to a playable audio excerpt."""


def map_segments_to_range(
    segments: Sequence[Mapping[str, object]],
    start_index: int,
    end_index: int,
    duration: float,
    before_seconds: float = 0,
    after_seconds: float = 0,
) -> tuple[float, float]:
    """Map an inclusive run of transcript rows to a clipped source-audio interval."""
    if (
        not isinstance(start_index, int)
        or isinstance(start_index, bool)
        or not isinstance(end_index, int)
        or isinstance(end_index, bool)
        or start_index < 0
        or end_index < start_index
        or end_index >= len(segments)
    ):
        raise AudioQuoteError("请选择连续且有效的转写片段。")

    duration = _finite_number(duration, "源音频时长")
    if duration <= 0:
        raise AudioQuoteError("源音频时长无效，无法导出音频摘录。")
    before = _padding(before_seconds, "起点")
    after = _padding(after_seconds, "终点")

    selected_times = [
        (
            _finite_number(segments[index].get("start"), "片段开始时间"),
            _finite_number(segments[index].get("end"), "片段结束时间"),
        )
        for index in range(start_index, end_index + 1)
    ]
    if any(end <= start for start, end in selected_times):
        raise AudioQuoteError("所选片段的时间范围无效。")

    # Enclose every selected row, including edited or slightly overlapping times.
    start = max(0.0, min(duration, min(item[0] for item in selected_times)))
    end = max(0.0, min(duration, max(item[1] for item in selected_times)))
    if end <= start:
        raise AudioQuoteError("所选片段超出源音频范围。")
    return max(0.0, start - before), min(duration, end + after)


def render_quote_note(
    meeting_name: str,
    segments: Sequence[Mapping[str, object]],
    quote_start: float,
    quote_end: float,
) -> str:
    """Render a concise Chinese text note for the selected audio excerpt."""
    if not segments:
        raise AudioQuoteError("没有选中的转写片段，无法生成摘录说明。")
    quote_start = _finite_number(quote_start, "摘录开始时间")
    quote_end = _finite_number(quote_end, "摘录结束时间")
    if quote_start < 0 or quote_end <= quote_start:
        raise AudioQuoteError("摘录时间范围无效。")

    # Strip directory components so a note never exposes the local data path.
    name = Path(str(meeting_name).replace("\\", "/")).name or "未命名会议"
    lines = [
        "会议音频摘录说明",
        "",
        f"原会议：{name}",
        f"音频时间范围：{_format_time(quote_start)}–{_format_time(quote_end)}",
        "",
        "摘录文字：",
    ]
    for segment in segments:
        start = _finite_number(segment.get("start"), "片段开始时间")
        end = _finite_number(segment.get("end"), "片段结束时间")
        if end <= start:
            raise AudioQuoteError("所选片段的时间范围无效。")
        speaker = str(segment.get("speaker") or "未标注").strip() or "未标注"
        text = str(segment.get("text") or "").strip()
        lines.append(f"[{_format_time(start)}–{_format_time(end)}] {speaker}：{text}")
    return "\n".join(lines) + "\n"


def _finite_number(value: object, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise AudioQuoteError(f"{label}无效。")
    try:
        number = float(value)
    except OverflowError as error:
        raise AudioQuoteError(f"{label}无效。") from error
    if not math.isfinite(number):
        raise AudioQuoteError(f"{label}无效。")
    return number


def _padding(value: object, label: str) -> float:
    seconds = _finite_number(value, f"{label}留白")
    if seconds < 0 or seconds > MAX_QUOTE_PADDING_SECONDS:
        raise AudioQuoteError(f"{label}留白须为 0 至 {MAX_QUOTE_PADDING_SECONDS:g} 秒。")
    return seconds


def _format_time(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02}.{milliseconds:03}"


def probe_duration(audio_path: Path) -> float:
    """Return the media duration in seconds using ffprobe."""
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        duration = float(result.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise AudioQuoteError("无法读取音视频时长，请确认已安装 FFmpeg 并检查文件。") from error
    if not math.isfinite(duration) or duration <= 0:
        raise AudioQuoteError("音视频时长无效，无法导出音频摘录。")
    return duration


def render_m4a_quote(source_path: Path, start: float, end: float, output_path: Path) -> None:
    """Encode the source audio in the requested interval as AAC in an M4A file."""
    start = _finite_number(start, "摘录开始时间")
    end = _finite_number(end, "摘录结束时间")
    if start < 0 or end <= start:
        raise AudioQuoteError("摘录时间范围无效。")
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source_path),
                "-ss",
                f"{start:.6f}",
                "-t",
                f"{end - start:.6f}",
                "-map",
                "0:a:0",
                "-vn",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(output_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise AudioQuoteError(
            "无法生成音频摘录，请确认文件包含可用音轨并已安装 FFmpeg。"
        ) from error
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise AudioQuoteError("FFmpeg 未生成有效的 M4A 音频摘录。")


def render_wav_excerpt(source_path: Path, start: float, end: float, output_path: Path) -> None:
    """Render the requested source-audio interval as PCM WAV without changing the source."""
    start = _finite_number(start, "摘录开始时间")
    end = _finite_number(end, "摘录结束时间")
    if start < 0 or end <= start:
        raise AudioQuoteError("摘录时间范围无效。")
    try:
        same_path = source_path.resolve() == output_path.resolve()
        same_file = (
            source_path.exists()
            and output_path.exists()
            and source_path.samefile(output_path)
        )
    except OSError as error:
        raise AudioQuoteError("无法访问源音频或摘录输出路径。") from error
    if same_path or same_file:
        raise AudioQuoteError("摘录输出路径不能覆盖源音频。")
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".audio-excerpt-", suffix=".wav", dir=output_path.parent, delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source_path),
                "-ss",
                f"{start:.6f}",
                "-t",
                f"{end - start:.6f}",
                "-map",
                "0:a:0",
                "-vn",
                "-c:a",
                "pcm_s16le",
                "-f",
                "wav",
                str(temporary_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
        if temporary_path is None or not temporary_path.is_file():
            raise AudioQuoteError("FFmpeg 未生成有效的 WAV 音频摘录。")
        if temporary_path.stat().st_size < 44:
            raise AudioQuoteError("FFmpeg 未生成有效的 WAV 音频摘录。")
        with temporary_path.open("rb") as excerpt_file:
            header = excerpt_file.read(12)
        if header[:4] not in {b"RIFF", b"RF64"} or header[8:12] != b"WAVE":
            raise AudioQuoteError("FFmpeg 未生成有效的 WAV 音频摘录。")
        try:
            probe_duration(temporary_path)
        except AudioQuoteError as error:
            raise AudioQuoteError("FFmpeg 未生成有效的 WAV 音频摘录。") from error
        os.replace(temporary_path, output_path)
    except AudioQuoteError:
        raise
    except (OSError, subprocess.SubprocessError) as error:
        raise AudioQuoteError(
            "无法生成 WAV 音频摘录，请确认文件包含可用音轨并已安装 FFmpeg。"
        ) from error
    finally:
        if temporary_path is not None:
            with suppress(OSError):
                temporary_path.unlink(missing_ok=True)
