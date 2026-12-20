"""发言人筛选 TXT 导出的 HTTP 持久化验证。"""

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


def _post_json(url: str, payload: dict[str, object]) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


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


def test_search_api_returns_speaker_segments_without_keyword(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "segments": [
                    {"start": 1.25, "end": 2.5, "text": "先确认方案。", "speaker": "林然"},
                    {"start": 3, "end": 4, "text": "补充预算。", "speaker": "周宁"},
                    {"start": 5, "end": 6, "text": "再确认日期。", "speaker": "林然"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        result = _post_json(
            f"{base_url}/api/search", {"query": "", "speaker": " 林然 "}
        )

    assert result["query"] == ""
    assert result["count"] == 2
    assert [hit["segment_index"] for hit in result["results"]] == [0, 2]
    assert [hit["context"] for hit in result["results"]] == ["先确认方案。", "再确认日期。"]
    assert [hit["start"] for hit in result["results"]] == [1.25, 5]
    assert all(hit["timestamp_available"] for hit in result["results"])


def test_search_api_returns_unlabeled_segments_without_keyword(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    original_content = json.dumps(
        {
            "segments": [
                {"start": 0, "end": 1, "text": "已标注发言。", "speaker": "林然"},
                {"start": 1, "end": 2, "text": "  未标注原文。  ", "speaker": None},
                {"start": 2, "end": 3, "text": "空白姓名。", "speaker": "  "},
                {"start": 3, "end": 4, "text": "另一个发言人。", "speaker": "周宁"},
                {"start": 4, "end": 5, "text": "没有姓名。"},
                {"start": 5, "end": 6, "text": "空姓名。", "speaker": ""},
            ]
        },
        ensure_ascii=False,
    )
    transcript_path.write_text(original_content, encoding="utf-8")

    with _serve_record(transcript_path) as base_url:
        result = _post_json(
            f"{base_url}/api/search", {"query": "", "unlabeled": True}
        )
        no_filter = _post_json(f"{base_url}/api/search", {"query": ""})
        _assert_bad_request(
            f"{base_url}/api/search",
            {"query": "", "unlabeled": True, "speaker": "林然"},
            "不能同时筛选",
        )

    assert result["query"] == ""
    assert result["count"] == 4
    assert [hit["segment_index"] for hit in result["results"]] == [1, 2, 4, 5]
    assert [hit["context"] for hit in result["results"]] == [
        "  未标注原文。  ", "空白姓名。", "没有姓名。", "空姓名。"
    ]
    assert no_filter == {"query": "", "count": 0, "results": []}
    assert transcript_path.read_text(encoding="utf-8") == original_content


def test_selected_export_renders_discrete_segments_as_markdown_and_csv(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "transcript.json"
    original_record = {
        "meeting_name": "产品评审",
        "segments": [
            {"start": 1.25, "end": 2.5, "text": "确认新版本。", "speaker": "林然"},
            {"start": 3, "end": 4, "text": '预算含有逗号, 需要确认。', "speaker": "周宁"},
            {"start": 5, "end": 6, "text": "决定周五发布。", "speaker": None},
        ],
    }
    original_content = json.dumps(original_record, ensure_ascii=False)
    transcript_path.write_text(original_content, encoding="utf-8")

    with _serve_record(transcript_path) as base_url:
        markdown, markdown_headers = _post_export(
            f"{base_url}/api/export",
            {"format": "markdown", "segment_indices": [2, 0, 2]},
        )
        csv_content, csv_headers = _post_export(
            f"{base_url}/api/export",
            {"format": "csv", "segment_indices": [2, 0]},
        )

    assert markdown == (
        "# 选中片段\n\n"
        "**00:00:01:250–00:00:02:500** 林然：确认新版本。\n\n"
        "**00:00:05:000–00:00:06:000** 未标注：决定周五发布。\n"
    )
    assert markdown_headers["Content-Type"] == "text/markdown; charset=utf-8"
    assert csv_content.splitlines() == [
        "start,end,speaker,text",
        "00:00:01:250,00:00:02:500,林然,确认新版本。",
        "00:00:05:000,00:00:06:000,未标注,决定周五发布。",
    ]
    assert csv_headers["Content-Type"] == "text/csv; charset=utf-8"
    assert transcript_path.read_text(encoding="utf-8") == original_content


def test_selected_export_rejects_invalid_indexes_and_formats(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript_path.write_text(
        json.dumps({"segments": [{"start": 0, "end": 1, "text": "发言。"}]}),
        encoding="utf-8",
    )

    with _serve_record(transcript_path) as base_url:
        url = f"{base_url}/api/export"
        for invalid_indices in (None, "0", 0, True, {"0": True}):
            _assert_bad_request(
                url, {"format": "markdown", "segment_indices": invalid_indices}, "必须是列表"
            )
        for format_name in ("markdown", "csv"):
            for invalid_indices in ([-1], [1], [True], [0.0], ["0"], [None]):
                _assert_bad_request(
                    url,
                    {"format": format_name, "segment_indices": invalid_indices},
                    "索引无效",
                )
        _assert_bad_request(
            url, {"format": "txt", "segment_indices": [0]}, "仅支持 Markdown 或 CSV"
        )
