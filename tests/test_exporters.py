"""Direct contract tests for document and bilingual subtitle exports."""

import json

import pytest

from meeting_transcript_studio.exporters import (
    render_bilingual_subtitles,
    render_export,
)

SEGMENTS = [
    {
        "start": 1.25,
        "end": 3.5,
        "text": "请周五前提交结果。",
        "speaker": "李伟",
    },
    {
        "start": 63.25,
        "end": 68.5,
        "text": "未标注的补充。",
        "speaker": None,
    },
]


@pytest.mark.parametrize(
    ("format_name", "expected"),
    [
        (
            "markdown",
            (
                "# 会议转写\n\n"
                "**00:00:01:250–00:00:03:500** 李伟：请周五前提交结果。\n\n"
                "**00:01:03:250–00:01:08:500** 未标注：未标注的补充。\n"
            ),
        ),
        (
            "txt",
            (
                "[00:00:01:250–00:00:03:500] 李伟：请周五前提交结果。\n"
                "[00:01:03:250–00:01:08:500] 未标注：未标注的补充。\n"
            ),
        ),
        (
            "srt",
            (
                "1\n00:00:01,250 --> 00:00:03,500\n李伟：请周五前提交结果。\n\n"
                "2\n00:01:03,250 --> 00:01:08,500\n未标注的补充。\n"
            ),
        ),
        (
            "vtt",
            (
                "WEBVTT\n\n"
                "00:00:01.250 --> 00:00:03.500\n李伟：请周五前提交结果。\n\n"
                "00:01:03.250 --> 00:01:08.500\n未标注的补充。\n"
            ),
        ),
        (
            "json",
            json.dumps(SEGMENTS, ensure_ascii=False, indent=2) + "\n",
        ),
    ],
)
def test_render_export_dispatches_formats_and_materializes_iterables(
    format_name: str, expected: str
) -> None:
    content = render_export((segment for segment in SEGMENTS), format_name)

    assert content == expected


@pytest.mark.parametrize(
    ("format_name", "expected"),
    [
        ("markdown", "# 会议转写\n"),
        ("txt", ""),
        ("srt", "\n"),
        ("vtt", "WEBVTT\n"),
        ("json", "[]\n"),
    ],
)
def test_render_export_preserves_empty_format_semantics(format_name: str, expected: str) -> None:
    assert render_export([], format_name) == expected


def test_render_export_rejects_unsupported_formats() -> None:
    with pytest.raises(ValueError, match="不支持的导出格式：xml"):
        render_export([], "xml")


def test_render_html_export_includes_record_metadata_and_escapes_untrusted_text() -> None:
    record = {
        "meeting_name": '发布评审 <script>alert("title")</script>',
        "meeting_date": "2026-12-14",
        "minutes_summary": "摘要 <img src=x onerror=alert(1)>\n第二行",
        "speakers": ["林然", '赵敏 <svg onload="alert(1)">'],
        "chapter_markers": [{"time": 4, "title": "决策 <script>bad()</script>"}],
        "topic_chapters": [{"start": 5, "end": 8, "title": "发布安排 & 风险"}],
        "segments": [
            {
                "start": 1.25,
                "end": 3.5,
                "text": '正文 <iframe src="https://example.test"></iframe>',
                "speaker": "林然",
            },
            {"start": 4, "end": 5, "text": "补充内容", "speaker": None},
        ],
    }

    content = render_export(record, "html")

    assert content.startswith("<!doctype html>")
    assert '<meta charset="utf-8">' in content
    assert "Content-Security-Policy" in content
    assert "2026-12-14" in content
    assert "会议摘要" in content and "第二行" in content
    assert "会议章节" in content and "议题章节" in content
    assert "发言人" in content and "林然" in content and "未标注" in content
    assert "00:00:01.250" in content and "00:00:03.500" in content
    assert "&lt;script&gt;" in content
    assert "&lt;img" in content
    assert "&lt;iframe" in content
    assert "&lt;svg" in content
    assert "<script>" not in content
    assert "<img" not in content
    assert "<iframe" not in content
    assert "<svg" not in content
    assert "https://example.test" not in content
    assert "<script src=" not in content


def test_render_html_export_supports_segment_iterables_and_empty_records() -> None:
    content = render_export((segment for segment in SEGMENTS), "html")
    empty_content = render_export([], "html")

    assert "未命名会议" in content
    assert "请周五前提交结果。" in content
    assert "未标注的补充。" in content
    assert "暂无转写片段。" in empty_content


@pytest.mark.parametrize(
    ("format_name", "expected"),
    [
        (
            "srt",
            (
                "1\n00:00:01,250 --> 00:00:03,500\n"
                "李伟：请周五前提交结果。\n"
                "We will ship it.\n"
            ),
        ),
        (
            "vtt",
            (
                "WEBVTT\n\n00:00:01.250 --> 00:00:03.500\n"
                "李伟：请周五前提交结果。\n"
                "We will ship it.\n"
            ),
        ),
    ],
)
def test_render_bilingual_subtitles_filters_missing_translations_and_trims_text(
    format_name: str, expected: str
) -> None:
    segments = [
        {
            **SEGMENTS[0],
            "translation": "  We will ship it.  ",
        },
        {**SEGMENTS[1], "translation": "   "},
        {"start": 4, "end": 5, "text": "没有译文", "translation": None},
    ]

    assert render_bilingual_subtitles((segment for segment in segments), format_name) == expected


def test_render_bilingual_subtitles_requires_a_translation() -> None:
    with pytest.raises(ValueError, match="没有可导出的双语片段"):
        render_bilingual_subtitles([{"text": "尚未翻译", "translation": "  "}])


def test_render_bilingual_subtitles_rejects_unsupported_formats() -> None:
    with pytest.raises(ValueError, match="双语字幕仅支持 SRT 或 VTT"):
        render_bilingual_subtitles([], "txt")
