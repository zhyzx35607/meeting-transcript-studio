"""字幕格式化功能测试。"""

import pytest

from meeting_transcript_studio.subtitle_export import render_subtitles


def test_render_srt_keeps_timestamps_text_and_speaker() -> None:
    content = render_subtitles(
        [
            {
                "start": 1.25,
                "end": 3.5,
                "text": "请周五前提交结果。",
                "speaker": "李伟",
            }
        ],
        "srt",
    )

    assert content == "1\n00:00:01,250 --> 00:00:03,500\n李伟：请周五前提交结果。\n"


def test_render_vtt_emits_header_and_unlabelled_caption() -> None:
    content = render_subtitles([{"start": 0, "end": 1.125, "text": "开始录制。"}], "vtt")

    assert content == "WEBVTT\n\n00:00:00.000 --> 00:00:01.125\n开始录制。\n"


def test_render_subtitles_rejects_other_formats() -> None:
    with pytest.raises(ValueError, match="SRT 或 VTT"):
        render_subtitles([], "txt")


@pytest.mark.parametrize(
    "segment",
    [
        {"end": 1, "text": "缺少开始时间"},
        {"start": 0, "text": "缺少结束时间"},
        {"start": float("nan"), "end": 1, "text": "无效时间"},
        {"start": -1, "end": 1, "text": "负时间"},
        {"start": 1, "end": 1, "text": "零时长"},
    ],
)
def test_render_subtitles_rejects_invalid_timestamps(segment: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        render_subtitles([segment], "srt")


@pytest.mark.parametrize("format_name", ["srt", "vtt"])
@pytest.mark.parametrize("segments", [[], [{"start": 0, "end": 1, "text": "  "}]])
def test_render_subtitles_rejects_empty_captions(
    segments: list[dict[str, object]], format_name: str
) -> None:
    with pytest.raises(ValueError):
        render_subtitles(segments, format_name)
