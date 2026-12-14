"""SRT/VTT 字幕解析回归测试。"""

from __future__ import annotations

import pytest

from meeting_transcript_studio.subtitle_export import render_subtitles
from meeting_transcript_studio.subtitle_import import parse_subtitles


def test_parse_srt_accepts_utf8_bom_crlf_numbering_and_multiline_speakers() -> None:
    content = (
        "\ufeff1\r\n"
        "00:00:01,250 --> 00:00:03,500\r\n"
        "李伟：请周五前\r\n"
        "提交结果。\r\n"
        "\r\n"
        "2\r\n"
        "00:00:04.000 --> 00:00:05.125\r\n"
        "没有标注的第二句。\r\n"
    ).encode("utf-8")

    assert parse_subtitles(content, "srt") == [
        {
            "start": 1.25,
            "end": 3.5,
            "text": "请周五前\n提交结果。",
            "speaker": "李伟",
        },
        {
            "start": 4.0,
            "end": 5.125,
            "text": "没有标注的第二句。",
            "speaker": None,
        },
    ]


def test_parse_vtt_skips_metadata_and_handles_short_timestamps_settings_voice_and_entities() -> None:
    content = """WEBVTT

NOTE
This note is metadata and must not become a caption.

STYLE
::cue { color: lime }

REGION
id:main

cue-1
00:01.125 --> 00:03.500 align:start position:20%
<v Alice>Hello &amp; <b>world</b></v>
line two

00:00:04.000 --> 00:00:05.000
Speaker：Plain text
"""

    assert parse_subtitles(content, "vtt") == [
        {
            "start": 1.125,
            "end": 3.5,
            "text": "Hello & world\nline two",
            "speaker": "Alice",
        },
        {
            "start": 4.0,
            "end": 5.0,
            "text": "Plain text",
            "speaker": "Speaker",
        },
    ]


def test_parse_vtt_supports_voice_class_and_preserves_source_order_with_overlap() -> None:
    content = """WEBVTT

00:00:05.000 --> 00:00:07.000
<v.class-name Bob>later cue</v>

00:00:01.000 --> 00:00:06.000
earlier cue
"""

    assert parse_subtitles(content, "vtt") == [
        {"start": 5.0, "end": 7.0, "text": "later cue", "speaker": "Bob"},
        {"start": 1.0, "end": 6.0, "text": "earlier cue", "speaker": None},
    ]


@pytest.mark.parametrize("format_name", ["srt", "vtt"])
def test_exported_subtitles_round_trip_timing_text_and_speaker(format_name: str) -> None:
    source = [
        {"start": 0.125, "end": 2.5, "text": "第一行\n第二行", "speaker": "周宁"},
        {"start": 3.0, "end": 4.75, "text": "无发言人", "speaker": None},
    ]

    parsed = parse_subtitles(render_subtitles(source, format_name), format_name)

    assert parsed == source


@pytest.mark.parametrize(
    ("content", "format_name"),
    [
        (b"\xff\xfe\x00", "srt"),
        (b"", "srt"),
        (b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\ntext\n", "srt"),
        (b"1\n00:00:01,000 --> 00:00:02,000\ntext\n", "vtt"),
        (
            b"1\n00:00:01,000 --> 00:00:02,000\n\n",
            "srt",
        ),
        (
            b"1\n00:00:01,000 --> 00:00:00,999\ntext\n",
            "srt",
        ),
        (
            b"WEBVTT\n\n00:00:01.000 --> 00:00:01.000\ntext\n",
            "vtt",
        ),
        (
            b"WEBVTT\n\n00:00:60.000 --> 00:01:01.000\ntext\n",
            "vtt",
        ),
        (
            b"1\n00:00:01,000 -> 00:00:02,000\ntext\n",
            "srt",
        ),
        (
            (
                b"1\n00:00:01,000 --> 00:00:02,000\ntext\n\n"
                b"2\nnot-a-time --> 00:00:03,000\nbroken\n"
            ),
            "srt",
        ),
    ],
)
def test_parse_subtitles_rejects_invalid_payloads(content: bytes, format_name: str) -> None:
    with pytest.raises(ValueError) as error:
        parse_subtitles(content, format_name)

    assert str(error.value)


def test_parse_subtitles_rejects_unsupported_format() -> None:
    with pytest.raises(ValueError, match="[\u4e00-\u9fff]"):
        parse_subtitles("text", "txt")
