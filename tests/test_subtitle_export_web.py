"""真实工作台中 SRT 和 VTT 导出错误与下载响应的 HTTP 验证。"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_speaker_stats_web import _run_real_app


def _post_export(base_url: str, format_name: str) -> tuple[int, object, bytes]:
    request = Request(
        f"{base_url}/api/export",
        data=json.dumps({"format": format_name}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, response.headers, response.read()
    except HTTPError as response:
        with response:
            return response.code, response.headers, response.read()


def _post_bilingual_export(base_url: str, format_name: str) -> tuple[int, object, bytes]:
    request = Request(
        f"{base_url}/api/export/bilingual",
        data=json.dumps({"format": format_name}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, response.headers, response.read()
    except HTTPError as response:
        with response:
            return response.code, response.headers, response.read()


def _assert_bad_subtitle_export(base_url: str, message: str) -> None:
    for format_name in ("srt", "vtt"):
        status, headers, body = _post_export(base_url, format_name)
        assert status == 400
        assert headers.get_content_type() == "application/json"
        error = json.loads(body.decode("utf-8"))["error"]
        assert message in error
        assert b"WEBVTT" not in body
        assert b" --> " not in body


def test_empty_bilingual_export_returns_clear_error(tmp_path: Path) -> None:
    with _run_real_app(tmp_path / "meeting-data", [], audio_available=False) as base_url:
        for format_name in ("srt", "vtt"):
            status, headers, body = _post_bilingual_export(base_url, format_name)
            assert status == 400
            assert headers.get_content_type() == "application/json"
            assert "没有可导出的字幕片段" in json.loads(body.decode("utf-8"))["error"]


def test_empty_saved_transcript_returns_clear_subtitle_export_error(tmp_path: Path) -> None:
    with _run_real_app(tmp_path / "meeting-data", [], audio_available=False) as base_url:
        _assert_bad_subtitle_export(base_url, "没有可导出的字幕片段")


def test_invalid_saved_timestamps_return_clear_subtitle_export_errors(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "meeting-data"
    with _run_real_app(
        data_dir,
        [{"start": float("nan"), "end": 1.0, "text": "无效时间戳", "speaker": None}],
        audio_available=False,
    ) as base_url:
        _assert_bad_subtitle_export(base_url, "字幕片段时间戳无效")

        (data_dir / "transcript.json").write_text(
            json.dumps(
                {
                    "segments": [
                        {"start": 3.0, "end": 2.0, "text": "结束早于开始", "speaker": None}
                    ],
                    "speakers": [],
                    "meeting_name": "时间戳校验",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        _assert_bad_subtitle_export(base_url, "字幕片段时间戳无效")


def test_saved_segments_export_with_download_headers_and_subtitle_content(
    tmp_path: Path,
) -> None:
    segments = [
        {"start": 1.25, "end": 2.5, "text": "确认发布计划。", "speaker": "甲方"}
    ]
    expected = {
        "srt": (
            "1\n00:00:01,250 --> 00:00:02,500\n甲方：确认发布计划。\n"
        ),
        "vtt": "WEBVTT\n\n00:00:01.250 --> 00:00:02.500\n甲方：确认发布计划。\n",
    }

    with _run_real_app(
        tmp_path / "meeting-data", segments, audio_available=False
    ) as base_url:
        for format_name, content in expected.items():
            status, headers, body = _post_export(base_url, format_name)
            assert status == 200
            assert headers.get_content_type() == (
                "application/x-subrip" if format_name == "srt" else "text/vtt"
            )
            assert headers.get("Content-Disposition") == (
                f'attachment; filename="transcript.{format_name}"'
            )
            assert int(headers["Content-Length"]) == len(body)
            assert body.decode("utf-8") == content
