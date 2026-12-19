"""真实 WAV 上的多段拼接与内容顺序冒烟测试。"""

from __future__ import annotations

import array
import math
import shutil
import subprocess
import wave
from pathlib import Path

import pytest

from meeting_transcript_studio.audio_quotes import probe_duration
from meeting_transcript_studio.selected_audio_clips import (
    SelectedAudioClipError,
    map_selected_segments,
    render_audio_interval_wav,
    render_selected_audio,
)

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"
SAMPLE_RATE = 16_000


def _decode_mono(path: Path) -> array.array[int]:
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-"]
    )
    samples = array.array("h")
    samples.frombytes(raw)
    return samples


def _correlation(left: array.array[int], right: array.array[int]) -> float:
    count = min(len(left), len(right))
    left = left[:count]
    right = right[:count]
    left_mean = sum(left) / count
    right_mean = sum(right) / count
    covariance = sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right))
    left_variance = sum((value - left_mean) ** 2 for value in left)
    right_variance = sum((value - right_mean) ** 2 for value in right)
    return covariance / math.sqrt(left_variance * right_variance)


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="真实音频导出测试需要 FFmpeg 和 ffprobe",
)
def test_two_noncontiguous_real_audio_clips_export_in_user_order(tmp_path: Path) -> None:
    with wave.open(str(FIXTURE), "rb") as source_file:
        source_samples = array.array("h", source_file.readframes(source_file.getnframes()))
    segments = [
        {"start": 0.0, "end": 2.0, "speaker": "甲", "text": "开场发言"},
        {"start": 9.0, "end": 11.0, "speaker": "乙", "text": "结束发言"},
    ]
    # 故意先选结尾、再选开头，确认拼接服从用户顺序而非时间排序。
    clips = map_selected_segments(segments, [1, 0], duration=11.0)
    output = tmp_path / "精选原声.m4a"
    render_selected_audio(FIXTURE, clips, output)

    assert probe_duration(output) == pytest.approx(4.0, abs=0.15)
    actual = _decode_mono(output)
    samples_per_clip = 2 * SAMPLE_RATE
    window = int(0.6 * SAMPLE_RATE)
    first = actual[int(0.3 * SAMPLE_RATE) : int(0.3 * SAMPLE_RATE) + window]
    second_start = samples_per_clip + int(0.3 * SAMPLE_RATE)
    second = actual[second_start : second_start + window]
    source_end = source_samples[9 * SAMPLE_RATE + int(0.3 * SAMPLE_RATE) :][:window]
    source_start = source_samples[int(0.3 * SAMPLE_RATE) :][:window]

    assert _correlation(first, source_end) > 0.8
    assert _correlation(second, source_start) > 0.8
    assert _correlation(first, source_end) > _correlation(first, source_start) + 0.3


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="真实音频导出测试需要 FFmpeg 和 ffprobe",
)
def test_contiguous_interval_exports_only_the_requested_wav_audio(tmp_path: Path) -> None:
    with wave.open(str(FIXTURE), "rb") as source_file:
        source_samples = array.array("h", source_file.readframes(source_file.getnframes()))
    output = tmp_path / "nested" / "连续摘录.wav"
    render_audio_interval_wav(FIXTURE, 4.0, 6.0, output)

    assert probe_duration(output) == pytest.approx(2.0, abs=0.03)
    assert output.stat().st_size < FIXTURE.stat().st_size
    actual = _decode_mono(output)
    window = int(0.6 * SAMPLE_RATE)
    actual_window = actual[int(0.3 * SAMPLE_RATE) : int(0.3 * SAMPLE_RATE) + window]
    expected_window = source_samples[4 * SAMPLE_RATE + int(0.3 * SAMPLE_RATE) :][:window]

    assert _correlation(actual_window, expected_window) > 0.99


def test_contiguous_interval_reports_missing_source_in_chinese(tmp_path: Path) -> None:
    with pytest.raises(SelectedAudioClipError, match="找不到会议原始录音"):
        render_audio_interval_wav(tmp_path / "missing.wav", 1.0, 2.0, tmp_path / "excerpt.wav")


def test_selected_audio_reports_missing_ffmpeg_in_chinese(tmp_path: Path, monkeypatch) -> None:
    def missing_ffmpeg(*_args, **_kwargs):
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(subprocess, "run", missing_ffmpeg)
    clips = map_selected_segments([{"start": 1.0, "end": 2.0}], [0], duration=10.0)

    with pytest.raises(SelectedAudioClipError, match="安装 FFmpeg"):
        render_selected_audio(FIXTURE, clips, tmp_path / "excerpt.m4a")


@pytest.mark.parametrize("export_format", ["wav", "m4a"])
@pytest.mark.parametrize("output_kind", ["same_path", "hard_link", "symbolic_link"])
def test_audio_export_preserves_source_when_output_aliases_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    export_format: str,
    output_kind: str,
) -> None:
    source = tmp_path / "meeting.wav"
    original_audio = b"original meeting audio"
    source.write_bytes(original_audio)
    output = source
    if output_kind == "hard_link":
        output = tmp_path / f"excerpt.{export_format}"
        output.hardlink_to(source)
    elif output_kind == "symbolic_link":
        output = tmp_path / f"excerpt.{export_format}"
        output.symlink_to(source)

    def unexpected_ffmpeg(*_args, **_kwargs):
        pytest.fail("输出路径与源录音相同时应在调用 FFmpeg 前报错")

    monkeypatch.setattr(subprocess, "run", unexpected_ffmpeg)
    with pytest.raises(SelectedAudioClipError, match="同一文件"):
        if export_format == "wav":
            render_audio_interval_wav(source, 1.0, 2.0, output)
        else:
            clips = map_selected_segments([{"start": 1.0, "end": 2.0}], [0], duration=10.0)
            render_selected_audio(source, clips, output)

    assert source.read_bytes() == original_audio
