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
