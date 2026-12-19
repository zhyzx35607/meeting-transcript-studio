"""校验会议 WAV 浏览器冒烟的落盘证据和实际解码结果。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def load_json(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError(f"会议片段证据缺失：{path.name}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"会议片段证据格式错误：{path.name}")
    return value


def require_all_true(value: object, label: str) -> int:
    if not isinstance(value, dict):
        raise TypeError(f"会议片段证据核验项类型错误：{label}")
    if not value:
        raise ValueError(f"会议片段证据缺少核验项：{label}")
    failed = [name for name, passed in value.items() if passed is not True]
    if failed:
        raise AssertionError(f"会议片段核验失败（{label}）：{failed}")
    return len(value)


def main() -> None:
    configured_directory = os.environ.get("MTS_SMOKE_EVIDENCE_DIR")
    if not configured_directory:
        raise RuntimeError("必须设置 MTS_SMOKE_EVIDENCE_DIR 以读取前一步烟测证据。")
    evidence_dir = Path(configured_directory).expanduser().resolve()
    report = load_json(evidence_dir / "run-report.json")
    boundary_report = load_json(evidence_dir / "audio-boundary-report.json")
    ffprobe_report = load_json(evidence_dir / "ffprobe.json")

    boundary_validation = boundary_report.get("boundary_validation")
    if not isinstance(boundary_validation, dict):
        raise TypeError("音频边界报告缺少有效的边界核验对象。")
    boundary_checks = boundary_validation.get("checks")
    require_all_true(boundary_checks, "独立边界报告")

    upload = report.get("upload")
    preview = report.get("preview")
    download_value = report.get("download")
    if not isinstance(upload, dict):
        raise TypeError("会议烟测报告缺少有效的源音频导入对象。")
    if upload.get("audio_available") is not True:
        raise AssertionError("会议烟测没有确认源录音可用。")
    if upload.get("transcription_stub_used") is not True:
        raise AssertionError("会议烟测未使用离线转写夹具。")
    if not isinstance(preview, dict):
        raise TypeError("会议烟测报告缺少有效的浏览器预听对象。")
    if preview.get("content_type") != "audio/wav":
        raise AssertionError("浏览器预听没有返回 audio/wav。")
    if not isinstance(download_value, str):
        raise TypeError("会议烟测报告缺少有效的导出文件路径。")
    download_path = Path(download_value).resolve()
    expected_download = (evidence_dir / "downloads" / "continuous-range.wav").resolve()
    if download_path != expected_download or not download_path.is_file():
        raise AssertionError("会议烟测导出的 WAV 文件缺失或路径不符。")
    if download_path.stat().st_size <= 44:
        raise AssertionError("会议烟测导出的 WAV 文件为空。")

    report_boundary_checks = report.get("audio_boundary_checks")
    require_all_true(report_boundary_checks, "下载音频边界")
    if boundary_checks != report_boundary_checks:
        raise AssertionError("独立边界报告与会议烟测报告中的核验项不一致。")
    require_all_true(report.get("no_audio_checks"), "无源音频状态")
    preservation = report.get("meeting_preservation")
    if not isinstance(preservation, dict):
        raise TypeError("会议烟测缺少有效的原会议数据保全报告。")
    require_all_true(preservation.get("checks"), "原会议数据保全")
    if report.get("browser_errors") != []:
        raise AssertionError("会议烟测存在浏览器错误。")
    for name in ("server.log", "run.log", "browser-errors.json"):
        if not (evidence_dir / name).is_file():
            raise FileNotFoundError(f"会议片段证据缺失：{name}")

    streams = ffprobe_report.get("streams")
    media_format = ffprobe_report.get("format")
    if (
        not isinstance(streams, list)
        or len(streams) != 1
    ):
        raise AssertionError("导出 WAV 必须包含且仅包含一条音轨。")
    if not isinstance(streams[0], dict):
        raise TypeError("ffprobe 音轨报告格式错误。")
    stream = streams[0]
    if (
        stream.get("codec_name") != "pcm_s16le"
        or stream.get("sample_rate") != "16000"
        or stream.get("channels") != 1
    ):
        raise AssertionError("导出 WAV 编码不是预期的 16 kHz 单声道 PCM。")
    if not isinstance(media_format, dict):
        raise TypeError("ffprobe 报告缺少有效的媒体格式对象。")
    duration = float(media_format["duration"])
    if abs(duration - 4.8) > 1 / 16_000:
        raise AssertionError(f"导出 WAV 时长不符：{duration} 秒。")

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("需要 ffmpeg 才能确认导出 WAV 可解码。")
    subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(download_path), "-f", "null", "-"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    print(
        "通过：会议片段恢复证据完整；连续 WAV 可解码，"
        f"时长 {duration:.1f} 秒，大小 {download_path.stat().st_size} 字节。"
    )
    print(f"证据目录：{evidence_dir}")


if __name__ == "__main__":
    try:
        main()
    except (
        AssertionError,
        FileNotFoundError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        print(f"失败：{error}", file=sys.stderr)
        raise
