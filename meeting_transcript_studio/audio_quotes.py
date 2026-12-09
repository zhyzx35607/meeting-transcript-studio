"""Audio probing and M4A excerpt generation for transcript segments."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path


class AudioQuoteError(ValueError):
    """Raised when a source cannot be mapped to a playable audio excerpt."""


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


def render_m4a_quote(
    source_path: Path, start: float, end: float, output_path: Path
) -> None:
    """Encode the source audio in the requested interval as AAC in an M4A file."""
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
