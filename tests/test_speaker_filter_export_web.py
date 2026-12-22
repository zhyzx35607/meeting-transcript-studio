"""筛选转写文档与字幕导出的 HTTP 持久化验证。"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.client import HTTPMessage
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.request import Request, urlopen

from meeting_transcript_studio.web import TranscriptRequestHandler


@contextmanager
def _serve_record(path: Path) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), TranscriptRequestHandler)
    server.transcript_path = path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _post_export(url: str, payload: dict[str, object]) -> tuple[str, HTTPMessage]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8"), response.headers


def _assert_bad_request(url: str, payload: dict[str, object], expected_detail: str) -> None:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            response.read()
    except HTTPError as error:
        assert error.code == 400
        assert error.headers.get("Content-Disposition") is None
        response = json.loads(error.read().decode("utf-8"))
        assert isinstance(response.get("error"), str)
        assert expected_detail in response["error"]
    else:
        raise AssertionError("Invalid speaker export request should return HTTP 400")


def test_txt_export_filters_persisted_segments_and_uses_safe_unicode_filename(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "meeting_date": "2026-12-14",
                "segments": [
                    {
                        "start": 63.25,
                        "end": 68.5,
                        "text": "确认新版本周五发布。",
                        "speaker": "林然（产品）",
                    },
                    {
                        "start": 70.0,
                        "end": 74.0,
                        "text": "研发团队提交测试结果。",
                        "speaker": "周宁",
                    },
                    {"start": 75.0, "end": 76.0, "text": "开场补充。", "speaker": None},
                    {"start": 77.0, "end": 78.0, "text": "未标注的结尾。"},
                    {
                        "start": 91.125,
                        "end": 92.0,
                        "text": "我再补充一项。",
                        "speaker": "林然（产品）",
                    },
                    {
                        "start": 93.0,
                        "end": 94.0,
                        "text": "恶意标签测试。",
                        "speaker": "赵敏\r\nX-Injected: forged",
                    },
                ],
                "speakers": ["林然（产品）", "周宁", "赵敏\r\nX-Injected: forged"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        content, headers = _post_export(
            f"{base_url}/api/export",
            {"format": "txt", "speaker": "林然（产品）"},
        )
        _, hostile_headers = _post_export(
            f"{base_url}/api/export",
            {"format": "txt", "speaker": "赵敏\r\nX-Injected: forged"},
        )

    assert content.splitlines() == [
        "[00:01:03:250–00:01:08:500] 林然（产品）：确认新版本周五发布。",
        "[00:01:31:125–00:01:32:000] 林然（产品）：我再补充一项。",
    ]
    disposition = headers["Content-Disposition"]
    assert "attachment" in disposition
    assert "filename*=UTF-8''" in disposition
    encoded_filename = disposition.split("filename*=UTF-8''", 1)[1]
    readable_filename = unquote(encoded_filename)
    assert "林然（产品）" in readable_filename
    assert readable_filename.endswith(".txt")
    assert "\r" not in readable_filename and "\n" not in readable_filename
    assert "\r" not in disposition and "\n" not in disposition
    assert headers.get_all("X-Injected") is None

    hostile_disposition = hostile_headers["Content-Disposition"]
    hostile_filename = unquote(
        hostile_disposition.split("filename*=UTF-8''", 1)[1]
    )
    assert "赵敏" in hostile_filename
    assert "\r" not in hostile_filename and "\n" not in hostile_filename
    assert "\r" not in hostile_disposition and "\n" not in hostile_disposition
    assert hostile_headers.get_all("X-Injected") is None


def test_markdown_export_includes_speaker_heading_timestamps_and_md_filename(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 63.25,
                        "end": 68.5,
                        "text": "确认新版本周五发布。",
                        "speaker": "林然（产品）",
                    },
                    {
                        "start": 70.0,
                        "end": 74.0,
                        "text": "研发团队提交测试结果。",
                        "speaker": "周宁",
                    },
                    {
                        "start": 91.125,
                        "end": 92.0,
                        "text": "我再补充一项。",
                        "speaker": "林然（产品）",
                    },
                ],
                "speakers": ["林然（产品）", "周宁"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        content, headers = _post_export(
            f"{base_url}/api/export",
            {"format": "markdown", "speaker": "林然（产品）"},
        )
        alias_content, alias_headers = _post_export(
            f"{base_url}/api/export",
            {"format": "md", "speaker": "林然（产品）"},
        )

    assert content == (
        "# 发言人摘要：林然（产品）\n\n"
        "**00:01:03:250–00:01:08:500** 林然（产品）：确认新版本周五发布。\n\n"
        "**00:01:31:125–00:01:32:000** 林然（产品）：我再补充一项。\n"
    )
    assert alias_content == content
    assert headers["Content-Type"] == "text/markdown; charset=utf-8"
    assert alias_headers["Content-Type"] == "text/markdown; charset=utf-8"
    for response_headers in (headers, alias_headers):
        disposition = response_headers["Content-Disposition"]
        filename = unquote(disposition.split("filename*=UTF-8''", 1)[1])
        assert filename == "林然（产品）-transcript.md"
        assert "\r" not in disposition and "\n" not in disposition


def test_subtitle_exports_filter_speaker_and_preserve_original_timestamps_and_order(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 63.25,
                        "end": 68.5,
                        "text": "确认新版本周五发布。",
                        "speaker": "林然（产品）",
                    },
                    {
                        "start": 70.0,
                        "end": 74.0,
                        "text": "研发团队提交测试结果。",
                        "speaker": "周宁",
                    },
                    {
                        "start": 91.125,
                        "end": 92.0,
                        "text": "我再补充一项。",
                        "speaker": "林然（产品）",
                    },
                ],
                "speakers": ["林然（产品）", "周宁"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    saved_record = transcript_path.read_bytes()
    expected_content = {
        "srt": (
            "1\n00:01:03,250 --> 00:01:08,500\n林然（产品）：确认新版本周五发布。\n\n"
            "2\n00:01:31,125 --> 00:01:32,000\n林然（产品）：我再补充一项。\n"
        ),
        "vtt": (
            "WEBVTT\n\n00:01:03.250 --> 00:01:08.500\n"
            "林然（产品）：确认新版本周五发布。\n\n"
            "00:01:31.125 --> 00:01:32.000\n林然（产品）：我再补充一项。\n"
        ),
    }
    expected_full_content = {
        "srt": (
            "1\n00:01:03,250 --> 00:01:08,500\n林然（产品）：确认新版本周五发布。\n\n"
            "2\n00:01:10,000 --> 00:01:14,000\n周宁：研发团队提交测试结果。\n\n"
            "3\n00:01:31,125 --> 00:01:32,000\n林然（产品）：我再补充一项。\n"
        ),
        "vtt": (
            "WEBVTT\n\n00:01:03.250 --> 00:01:08.500\n"
            "林然（产品）：确认新版本周五发布。\n\n"
            "00:01:10.000 --> 00:01:14.000\n周宁：研发团队提交测试结果。\n\n"
            "00:01:31.125 --> 00:01:32.000\n林然（产品）：我再补充一项。\n"
        ),
    }

    with _serve_record(transcript_path) as base_url:
        url = f"{base_url}/api/export"
        for format_name, expected in expected_content.items():
            full_before, _headers = _post_export(url, {"format": format_name})
            content, headers = _post_export(
                url,
                {"format": format_name, "speaker": "林然（产品）"},
            )
            full_after, full_headers = _post_export(url, {"format": format_name})

            assert content == expected
            assert full_before == full_after == expected_full_content[format_name]
            assert full_headers["Content-Disposition"] == (
                f'attachment; filename="transcript.{format_name}"'
            )
            assert headers["Content-Type"] == (
                "application/x-subrip; charset=utf-8"
                if format_name == "srt"
                else "text/vtt; charset=utf-8"
            )
            disposition = headers["Content-Disposition"]
            filename = unquote(disposition.split("filename*=UTF-8''", 1)[1])
            assert filename == f"林然（产品）-transcript.{format_name}"
            assert "\r" not in disposition and "\n" not in disposition

    assert transcript_path.read_bytes() == saved_record


def test_subtitle_exports_combine_filters_without_clipping_or_reordering(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 1, "end": 2, "text": "周五提前讨论。", "speaker": "林然"},
                    {"start": 3, "end": 4, "text": "周五发布。", "speaker": "林然"},
                    {"start": 4, "end": 5, "text": "预算待确认。", "speaker": "林然"},
                    {"start": 5, "end": 6, "text": "周五测试。", "speaker": "周宁"},
                    {"start": 7, "end": 9, "text": "周五补充结论。"},
                    {"start": 6, "end": 7, "text": "周五更新议程。", "speaker": None},
                    {"start": 8, "end": 8.25, "text": "其他未标注发言。"},
                    {"start": 9, "end": 10, "text": "周五稍后补充。"},
                    {"start": 11, "end": 12, "text": "周五稍后确认。", "speaker": "林然"},
                ],
                "speakers": ["林然", "周宁"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    saved_record = transcript_path.read_bytes()
    expected_captions = [
        ("00:00:03.000 --> 00:00:04.000", "林然：周五发布。"),
        ("00:00:04.000 --> 00:00:05.000", "林然：预算待确认。"),
        ("00:00:05.000 --> 00:00:06.000", "周宁：周五测试。"),
        ("00:00:07.000 --> 00:00:09.000", "周五补充结论。"),
        ("00:00:06.000 --> 00:00:07.000", "周五更新议程。"),
        ("00:00:08.000 --> 00:00:08.250", "其他未标注发言。"),
    ]
    filter_cases = (
        ({}, (0, 1, 2, 3, 4, 5)),
        ({"query": "周五"}, (0, 2, 3, 4)),
        ({"query": "周五", "speaker": "林然"}, (0,)),
        ({"unlabeled": True}, (3, 4, 5)),
        ({"query": "周五", "unlabeled": True}, (3, 4)),
    )

    with _serve_record(transcript_path) as base_url:
        for format_name in ("srt", "vtt"):
            for filters, positions in filter_cases:
                content, _headers = _post_export(
                    f"{base_url}/api/export",
                    {
                        "format": format_name,
                        "start": 3.5,
                        "end": 8.5,
                        **filters,
                    },
                )
                expected_cues = []
                for cue_number, position in enumerate(positions, start=1):
                    timestamp, text = expected_captions[position]
                    if format_name == "srt":
                        expected_cues.append(
                            f"{cue_number}\n{timestamp.replace('.', ',')}\n{text}"
                        )
                    else:
                        expected_cues.append(f"{timestamp}\n{text}")
                prefix = "WEBVTT\n\n" if format_name == "vtt" else ""
                assert content == prefix + "\n\n".join(expected_cues) + "\n"

    assert transcript_path.read_bytes() == saved_record


def test_subtitle_exports_reject_empty_filtered_results_without_download(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 1.0,
                        "end": 2.0,
                        "text": "讨论发布计划。",
                        "speaker": "林然",
                    }
                ],
                "speakers": ["林然"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    saved_record = transcript_path.read_bytes()

    with _serve_record(transcript_path) as base_url:
        url = f"{base_url}/api/export"
        for format_name in ("srt", "vtt"):
            for filters, detail in (
                ({"speaker": "林然", "query": "不存在的关键词"}, "没有找到符合筛选条件"),
                ({"start": 8.1, "end": 8.9}, "时间范围内没有找到符合条件"),
                ({"unlabeled": True}, "没有找到符合筛选条件"),
            ):
                _assert_bad_request(url, {"format": format_name, **filters}, detail)
        for format_name in ("json", "html", "pdf", "unsupported"):
            _assert_bad_request(
                url, {"format": format_name, "speaker": "林然"}, "仅支持"
            )

    assert transcript_path.read_bytes() == saved_record


def test_txt_export_rejects_empty_unknown_and_unlabelled_speakers(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {"start": 0, "end": 1, "text": "已标注发言。", "speaker": "林然"},
                    {"start": 1, "end": 2, "text": "未标注发言。", "speaker": None},
                ],
                "speakers": ["林然"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        url = f"{base_url}/api/export"
        _assert_bad_request(url, {"format": "txt", "speaker": "   "}, "发言人")
        _assert_bad_request(url, {"format": "txt", "speaker": "不存在的人"}, "发言人")
        _assert_bad_request(
            url,
            {"format": "txt", "speaker": "林然", "unlabeled": True},
            "不能同时使用",
        )

        transcript_path.write_text(
            json.dumps(
                {
                    "meeting_name": "无发言人标注的评审",
                    "segments": [{"start": 0, "end": 1, "text": "尚未标注的发言。"}],
                    "speakers": [],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        _assert_bad_request(url, {"format": "txt", "speaker": "林然"}, "发言人")


def test_txt_export_filters_by_query_and_speaker(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 63.25,
                        "end": 68.5,
                        "text": "周五发布新版本。",
                        "speaker": "林然",
                    },
                    {
                        "start": 70.0,
                        "end": 74.0,
                        "text": "周五提交测试结果。",
                        "speaker": "周宁",
                    },
                    {
                        "start": 80.0,
                        "end": 81.5,
                        "text": "周五确认上线。",
                        "speaker": "林然",
                    },
                    {
                        "start": 91.0,
                        "end": 92.0,
                        "text": "更新预算。",
                        "speaker": "林然",
                    },
                ],
                "speakers": ["林然", "周宁"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        content, _headers = _post_export(
            f"{base_url}/api/export",
            {"format": "txt", "query": "周五", "speaker": "林然"},
        )

    assert content.splitlines() == [
        "[00:01:03:250–00:01:08:500] 林然：周五发布新版本。",
        "[00:01:20:000–00:01:21:500] 林然：周五确认上线。",
    ]


def test_txt_export_filters_by_time_range_and_keeps_original_timestamps(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 1.0,
                        "end": 2.5,
                        "text": "范围之前。",
                        "speaker": "林然",
                    },
                    {
                        "start": 3.0,
                        "end": 4.0,
                        "text": "先确认发布时间。",
                        "speaker": "周宁",
                    },
                    {
                        "start": 5.0,
                        "end": 6.0,
                        "text": "再补充测试计划。",
                        "speaker": "林然",
                    },
                    {
                        "start": 6.1,
                        "end": 7.0,
                        "text": "范围之后。",
                        "speaker": "周宁",
                    },
                ],
                "speakers": ["林然", "周宁"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        content, _headers = _post_export(
            f"{base_url}/api/export",
            {"format": "txt", "start": 3.5, "end": 5.5},
        )

    assert content.splitlines() == [
        "[00:00:03:000–00:00:04:000] 周宁：先确认发布时间。",
        "[00:00:05:000–00:00:06:000] 林然：再补充测试计划。",
    ]


def test_txt_export_rejects_empty_invalid_and_incomplete_time_ranges(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {"start": 1.0, "end": 2.0, "text": "讨论发布计划。", "speaker": "林然"}
                ],
                "speakers": ["林然"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        url = f"{base_url}/api/export"
        _assert_bad_request(
            url,
            {"format": "txt", "start": 8.1, "end": 8.9},
            "时间范围",
        )
        _assert_bad_request(
            url,
            {"format": "txt", "start": 5, "end": 3},
            "不能晚于",
        )
        _assert_bad_request(url, {"format": "txt", "start": 1}, "结束时间")


def test_markdown_export_filters_by_query_without_speaker_filter(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 1.5,
                        "end": 3.0,
                        "text": "预算下周复核。",
                        "speaker": "林然",
                    },
                    {
                        "start": 4.0,
                        "end": 5.0,
                        "text": "风险清单已更新。",
                        "speaker": "周宁",
                    },
                    {
                        "start": 7.125,
                        "end": 7.875,
                        "text": "预算仍需确认。",
                        "speaker": "周宁",
                    },
                ],
                "speakers": ["林然", "周宁"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        content, _headers = _post_export(
            f"{base_url}/api/export",
            {"format": "markdown", "query": "预算"},
        )

    assert content == (
        "# 产品评审\n\n"
        "**00:00:01:500–00:00:03:000** 林然：预算下周复核。\n\n"
        "**00:00:07:125–00:00:07:875** 周宁：预算仍需确认。\n"
    )


def test_txt_export_can_filter_matching_unlabelled_segments(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "产品评审",
                "segments": [
                    {
                        "start": 0.25,
                        "end": 1.25,
                        "text": "周五更新议程。",
                        "speaker": None,
                    },
                    {
                        "start": 2.0,
                        "end": 3.0,
                        "text": "周五提交结果。",
                        "speaker": "林然",
                    },
                    {"start": 4.0, "end": 5.0, "text": "议程仍待确认。"},
                ],
                "speakers": ["林然"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        content, _headers = _post_export(
            f"{base_url}/api/export",
            {"format": "txt", "query": "周五", "unlabeled": True},
        )

    assert content.splitlines() == [
        "[00:00:00:250–00:00:01:250] 未标注：周五更新议程。",
    ]


def test_txt_export_combines_time_range_with_query_speaker_and_unlabelled_filters(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 1, "end": 2, "text": "周五提前讨论。", "speaker": "林然"},
                    {"start": 3, "end": 4, "text": "周五发布。", "speaker": "林然"},
                    {"start": 4, "end": 5, "text": "预算待确认。", "speaker": "林然"},
                    {"start": 5, "end": 6, "text": "周五测试。", "speaker": "周宁"},
                    {"start": 6, "end": 7, "text": "周五更新议程。", "speaker": None},
                    {"start": 7, "end": 8, "text": "周五补充结论。"},
                    {"start": 8, "end": 8.25, "text": "其他未标注发言。"},
                    {"start": 9, "end": 10, "text": "周五稍后补充。"},
                    {"start": 11, "end": 12, "text": "周五稍后确认。", "speaker": "林然"},
                ],
                "speakers": ["林然", "周宁"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        url = f"{base_url}/api/export"
        payload = {"format": "txt", "query": "周五", "start": 3.5, "end": 8.5}
        query_content, _headers = _post_export(url, payload)
        speaker_content, _headers = _post_export(url, {**payload, "speaker": "林然"})
        unlabelled_content, _headers = _post_export(url, {**payload, "unlabeled": True})

    assert query_content.splitlines() == [
        "[00:00:03:000–00:00:04:000] 林然：周五发布。",
        "[00:00:05:000–00:00:06:000] 周宁：周五测试。",
        "[00:00:06:000–00:00:07:000] 未标注：周五更新议程。",
        "[00:00:07:000–00:00:08:000] 未标注：周五补充结论。",
    ]
    assert speaker_content.splitlines() == [
        "[00:00:03:000–00:00:04:000] 林然：周五发布。",
    ]
    assert unlabelled_content.splitlines() == [
        "[00:00:06:000–00:00:07:000] 未标注：周五更新议程。",
        "[00:00:07:000–00:00:08:000] 未标注：周五补充结论。",
    ]


def test_txt_export_includes_both_closed_boundaries_for_single_time_point(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 0, "end": 2.9, "text": "时间点之前。"},
                    {"start": 1, "end": 3, "text": "恰好结束。"},
                    {"start": 2, "end": 4, "text": "包含时间点。"},
                    {"start": 3, "end": 5, "text": "恰好开始。"},
                    {"start": 3.1, "end": 6, "text": "时间点之后。"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        content, _headers = _post_export(
            f"{base_url}/api/export",
            {"format": "txt", "start": 3, "end": 3},
        )

    assert content.splitlines() == [
        "[00:00:01:000–00:00:03:000] 未标注：恰好结束。",
        "[00:00:02:000–00:00:04:000] 未标注：包含时间点。",
        "[00:00:03:000–00:00:05:000] 未标注：恰好开始。",
    ]


def test_txt_export_rejects_invalid_time_values_and_end_without_start(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps({"segments": [{"start": 0, "end": 2, "text": "讨论发布计划。"}]}),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        url = f"{base_url}/api/export"
        for field, label in (("start", "开始时间"), ("end", "结束时间")):
            for value, detail in (
                (-1, "无效"),
                (True, "必须是秒数"),
                (False, "必须是秒数"),
                ("1", "必须是秒数"),
                (None, "必须是秒数"),
                (float("nan"), "无效"),
                (float("inf"), "无效"),
                (float("-inf"), "无效"),
            ):
                payload = {"format": "txt", "start": 0, "end": 2, field: value}
                _assert_bad_request(url, payload, f"{label}{detail}")
        _assert_bad_request(
            url,
            {"format": "txt", "end": 2},
            "起始时间和结束时间必须同时提供",
        )
