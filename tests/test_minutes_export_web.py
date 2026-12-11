"""会议纪要 PDF 的 HTTP 持久化与导出冒烟测试。"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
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


def _json_request(
    url: str, method: str = "GET", payload: dict[str, object] | None = None
) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def _export_pdf(url: str, options: dict[str, bool]) -> bytes:
    request = Request(
        url,
        data=json.dumps(options).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        assert response.headers.get_content_type() == "application/pdf"
        assert "attachment" in response.headers.get("Content-Disposition", "")
        return response.read()


def test_existing_transcript_saves_minutes_and_exports_printable_pdf(tmp_path: Path) -> None:
    transcript_path = tmp_path / "transcript.json"
    transcript = {
        "meeting_name": "产品规划评审会",
        "meeting_date": "2026-12-10",
        "segments": [
            {
                "start": 63.25,
                "end": 68.5,
                "text": "今天确认新版本在四月发布。",
                "speaker": "张敏",
            },
            {
                "start": 70.0,
                "end": 74.0,
                "text": "研发团队周五提交测试结果。",
                "speaker": "李伟",
            },
        ],
        "speakers": ["张敏", "李伟"],
        "speaker_colors": {},
        "chapter_markers": [],
    }
    transcript_path.write_text(json.dumps(transcript, ensure_ascii=False), encoding="utf-8")

    with _serve_record(transcript_path) as base_url:
        minutes = _json_request(f"{base_url}/api/minutes")
        assert minutes["meeting_name"] == "产品规划评审会"
        assert minutes["meeting_date"] == "2026-12-10"
        assert [segment["speaker"] for segment in minutes["segments"]] == ["张敏", "李伟"]

        saved = _json_request(
            f"{base_url}/api/minutes/save",
            "POST",
            {
                "meeting_name": minutes["meeting_name"],
                "meeting_date": minutes["meeting_date"],
                "summary": "确认四月发布，研发团队周五提交测试结果。",
            },
        )
        assert saved["summary"] == "确认四月发布，研发团队周五提交测试结果。"

        pdf = _export_pdf(
            f"{base_url}/api/minutes/export",
            {"show_speakers": True, "show_timestamps": True, "include_transcript": True},
        )
        unlabelled_pdf = _export_pdf(
            f"{base_url}/api/minutes/export",
            {"show_speakers": False, "show_timestamps": False, "include_transcript": True},
        )

    saved_record = json.loads(transcript_path.read_text(encoding="utf-8"))
    assert saved_record["minutes_summary"] == "确认四月发布，研发团队周五提交测试结果。"
    assert saved_record["segments"] == transcript["segments"]
    assert pdf.startswith(b"%PDF-")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert len(pdf) > 1_000

    # Poppler is available in the local smoke environment and confirms the exported
    # document can be opened and its Chinese content is searchable. CI remains portable.
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        pdf_path = tmp_path / "minutes.pdf"
        pdf_path.write_bytes(pdf)
        extracted = subprocess.run(
            [pdftotext, str(pdf_path), "-"], check=True, capture_output=True, text=True
        ).stdout
        assert "产品规划评审会" in extracted
        assert "2026年12月10日" in extracted
        assert "张敏" in extracted
        assert "01:03" in extracted
        assert "确认四月发布" in extracted
        assert "今天确认新版本在四月发布" in extracted

        unlabelled_path = tmp_path / "minutes-without-labels.pdf"
        unlabelled_path.write_bytes(unlabelled_pdf)
        unlabelled_text = subprocess.run(
            [pdftotext, str(unlabelled_path), "-"], check=True, capture_output=True, text=True
        ).stdout
        assert "今天确认新版本在四月发布" in unlabelled_text
        assert "张敏" not in unlabelled_text
        assert "01:03" not in unlabelled_text
