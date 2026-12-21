uv run --locked python - <<'PY'
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

root = Path("evidence/meeting-segment-ci-recovery-2026-12-21")
download = root / "download"
verification = root / "verification"
source_path = download / "source-transcript.json"
transcript_path = download / "transcript.txt"
status_path = download / "http-status.log"
server_path = download / "server.log"

segments = [
    {"start": 0.0, "end": 1.5, "text": "范围之前的内容。", "speaker": "林然"},
    {"start": 1.0, "end": 2.25, "text": "左边界相交的内容。", "speaker": "林然"},
    {"start": 1.5, "end": 2.0, "text": "恰好在起点结束的内容。", "speaker": "周宁"},
    {"start": 2.0, "end": 2.75, "text": "从起点开始的内容。", "speaker": "周宁"},
    {"start": 2.75, "end": 3.5, "text": "完全包含的内容。", "speaker": "  "},
    {"start": 4.0, "end": 5.0, "text": "在终点结束的内容。"},
    {"start": 4.5, "end": 6.0, "text": "右边界相交的内容。", "speaker": "林然"},
    {"start": 5.0, "end": 5.5, "text": "恰好从终点开始的内容。", "speaker": "周宁"},
    {"start": 6.5, "end": 7.0, "text": "范围之后的内容。", "speaker": "周宁"},
]
start = 2.0
end = 5.0


def timestamp(seconds: float) -> str:
    millis = round(seconds * 1000)
    hours, remainder = divmod(millis, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}:{millis:03d}"


source_bytes = source_path.read_bytes()
transcript_bytes = transcript_path.read_bytes()
status_bytes = status_path.read_bytes()
server_bytes = server_path.read_bytes()
source = json.loads(source_bytes.decode("utf-8"))
transcript = transcript_bytes.decode("utf-8")
status_log = status_bytes.decode("utf-8")
server_log = server_bytes.decode("utf-8")
selected = [segment for segment in segments if segment["start"] <= end and segment["end"] >= start]
expected_lines = [
    f"[{timestamp(segment['start'])}–{timestamp(segment['end'])}] "
    f"{str(segment.get('speaker') or '').strip() or '未标注'}：{segment['text']}"
    for segment in selected
]
actual_lines = transcript.splitlines()
line_pattern = re.compile(
    r"^\[(?P<start>\d{2}:\d{2}:\d{2}:\d{3})–(?P<end>\d{2}:\d{2}:\d{2}:\d{3})\] "
    r"(?P<speaker>[^：]+)：(?P<text>.*)$"
)
parsed_lines = [line_pattern.fullmatch(line).groupdict() for line in actual_lines]
expected_source = {
    "segments": segments,
    "speakers": ["林然", "周宁"],
    "meeting_name": "CI 会议片段恢复冒烟",
    "meeting_date": "2026-12-18",
    "chapter_markers": [],
    "topic_chapters": None,
    "topic_chapters_generated": False,
    "speaker_colors": {},
    "undo_segments": None,
    "undo_patches": None,
    "minutes_summary": "",
}
expected_headers = {
    "content_type": "text/plain; charset=utf-8",
    "content_disposition": 'attachment; filename="transcript.txt"',
}
checks = {
    "source_utf8": source_bytes.decode("utf-8") is not None,
    "transcript_utf8": transcript_bytes.decode("utf-8") is not None,
    "http_status_utf8": status_bytes.decode("utf-8") is not None,
    "server_log_utf8": server_bytes.decode("utf-8") is not None,
    "source_fixture_unchanged": source == expected_source,
    "closed_interval_rule": [
        i for i, segment in enumerate(segments)
        if segment["start"] <= end and segment["end"] >= start
    ] == list(range(1, 8)),
    "exactly_seven_output_lines": len(actual_lines) == 7,
    "line_format_matches": all(parsed_lines),
    "selected_order_matches": actual_lines == expected_lines,
    "raw_timestamps_preserved": [
        (line["start"], line["end"]) for line in parsed_lines
    ] == [(timestamp(segment["start"]), timestamp(segment["end"])) for segment in selected],
    "speakers_preserved": [line["speaker"] for line in parsed_lines]
    == [str(segment.get("speaker") or "").strip() or "未标注" for segment in selected],
    "text_preserved": [line["text"] for line in parsed_lines]
    == [segment["text"] for segment in selected],
    "headers_match": (
        f"Content-Type: {expected_headers['content_type']}" in status_log
        and f"Content-Disposition: {expected_headers['content_disposition']}" in status_log
    ),
    "http_statuses_ok": "POST /api/meetings/select -> HTTP 200" in status_log
    and "POST /api/export -> HTTP 200" in status_log,
    "server_requests_ok": all(
        f'"{request} HTTP/1.1" 200' in server_log
        for request in ("GET /", "POST /api/meetings/select", "POST /api/export")
    ),
    "server_has_no_traceback": "Traceback" not in server_log,
}
checks["all_checks_passed"] = all(checks.values())
result = {
    "artifact": {
        "source": str(source_path),
        "transcript": str(transcript_path),
        "http_status": str(status_path),
        "server_log": str(server_path),
        "sha256": {
            "source-transcript.json": hashlib.sha256(source_bytes).hexdigest(),
            "transcript.txt": hashlib.sha256(transcript_bytes).hexdigest(),
        },
    },
    "range": {
        "start_seconds": start,
        "end_seconds": end,
        "rule": "segment.start <= range_end and segment.end >= range_start",
        "selected_source_indices": [i for i, segment in enumerate(segments) if segment in selected],
        "selected_count": len(selected),
        "excluded_boundary_indices": [0, 8],
    },
    "expected_lines": expected_lines,
    "actual_lines": actual_lines,
    "checks": checks,
}
verification.joinpath("01-transcript-verification.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
if not checks["all_checks_passed"]:
    raise SystemExit(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps({"all_checks_passed": True, "selected_count": len(selected), "output_lines": len(actual_lines)}, ensure_ascii=False))
PY
