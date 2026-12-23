"""Exercise the meeting calendar download through a real local app instance.

The smoke fixture is a sanitized saved transcript. It does not run transcription.
Run with ``python scripts/smoke_meeting_calendar_export.py`` in an environment
that has the ``icalendar`` package installed.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    from icalendar import Calendar
except ImportError as error:
    raise SystemExit("Calendar export smoke requires the icalendar package.") from error


ROOT = Path(__file__).resolve().parents[1]
EXPORT_PATH = "/api/meeting-calendar/export?format=ics"
MEETING_NAME = "产品路线评审会"
MEETING_DATE = "2026-12-21"
MEETING_START_TIME = "09:30"
MEETING_DURATION_MINUTES = 45
MEETING_TIMEZONE = "Asia/Shanghai"
MEETING_SUMMARY = "确认春季版本范围，研发团队于周五前提交测试计划。"


def unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def prepare_meeting(data_dir: Path) -> tuple[str, Path, bytes]:
    meeting_id = uuid.uuid4().hex
    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    record = {
        "meeting_name": MEETING_NAME,
        "meeting_date": MEETING_DATE,
        "meeting_start_time": MEETING_START_TIME,
        "meeting_duration_minutes": MEETING_DURATION_MINUTES,
        "meeting_timezone": MEETING_TIMEZONE,
        "minutes_summary": MEETING_SUMMARY,
        "segments": [
            {"start": 1.0, "end": 3.0, "text": "确认春季版本范围。", "speaker": "林青"}
        ],
        "speakers": ["林青"],
        "chapter_markers": [],
        "speaker_colors": {},
    }
    transcript_path = meeting_dir / "transcript.json"
    transcript_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meeting_id, transcript_path, transcript_path.read_bytes()


def start_app(port: int, data_dir: Path, log_path: Path) -> tuple[subprocess.Popen[bytes], object]:
    command = [
        sys.executable,
        "-B",
        "-c",
        f"from meeting_transcript_studio.web import serve; serve(host='127.0.0.1', port={port})",
    ]
    log_file = log_path.open("wb")
    environment = os.environ.copy()
    environment["MTS_DATA_DIR"] = str(data_dir)
    process = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=log_file, stderr=subprocess.STDOUT)
    return process, log_file


def stop_app(process: subprocess.Popen[bytes], log_file: object) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    log_file.close()  # type: ignore[attr-defined]


def wait_for_server(process: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("The meeting studio exited before its HTTP server became ready.")
        try:
            with urllib.request.urlopen(base_url, timeout=1):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)
    raise RuntimeError("Timed out waiting for the meeting studio HTTP server.")


def verify_calendar(download_path: Path, source_url: str) -> None:
    calendar = Calendar.from_ical(download_path.read_bytes())
    events = calendar.walk("VEVENT")
    assert len(events) == 1, f"Expected one meeting event, got {len(events)}."
    event = events[0]

    assert str(event.get("summary")) == MEETING_NAME
    start = event.decoded("dtstart")
    end = event.decoded("dtend")
    assert isinstance(start, datetime) and isinstance(end, datetime), (
        "The meeting event must include a timed start and end."
    )
    expected_start = datetime.fromisoformat(f"{MEETING_DATE}T{MEETING_START_TIME}").replace(
        tzinfo=ZoneInfo(MEETING_TIMEZONE)
    )
    expected_end = expected_start + timedelta(minutes=MEETING_DURATION_MINUTES)
    assert start == expected_start, f"Unexpected meeting start: {start!r}"
    assert end == expected_end, f"Unexpected meeting end: {end!r}"
    zone = getattr(start.tzinfo, "key", None) or getattr(start.tzinfo, "zone", None)
    assert zone == MEETING_TIMEZONE, f"Unexpected event timezone: {start.tzinfo!r}"
    assert MEETING_SUMMARY in str(event.get("description")), "Chinese meeting summary is missing."
    assert str(event.get("url")) == source_url, f"Unexpected source URL: {event.get('url')!r}"


def run() -> None:
    requested_temp_dir = os.environ.get("TMPDIR")
    temp_parent = Path(requested_temp_dir) if requested_temp_dir else Path(tempfile.gettempdir())
    if not temp_parent.is_dir() or not os.access(temp_parent, os.W_OK):
        temp_parent = Path(tempfile.gettempdir())

    with tempfile.TemporaryDirectory(
        prefix="meeting-calendar-export-smoke-", dir=temp_parent
    ) as temporary:
        temp_dir = Path(temporary)
        data_dir = temp_dir / "meeting-data"
        log_path = temp_dir / "server.log"
        downloads = temp_dir / "downloads"
        downloads.mkdir()
        port = unused_port()
        base_url = f"http://127.0.0.1:{port}"
        meeting_id, transcript_path, original_record = prepare_meeting(data_dir)
        source_url = f"{base_url}/?meeting={meeting_id}"
        app, log_file = start_app(port, data_dir, log_path)
        try:
            wait_for_server(app, base_url)
            export_url = f"{base_url}{EXPORT_PATH}&meeting={meeting_id}"
            with urllib.request.urlopen(export_url, timeout=15) as response:
                assert response.status == 200
                assert response.headers.get_content_type() == "text/calendar"
                assert ".ics" in response.headers.get("Content-Disposition", "").lower()
                download_path = downloads / "meeting.ics"
                download_path.write_bytes(response.read())

            verify_calendar(download_path, source_url)
            assert transcript_path.read_bytes() == original_record, (
                "Calendar export modified the persisted meeting transcript."
            )
            log = log_path.read_text(encoding="utf-8", errors="replace")
            assert "Traceback" not in log, f"The app server logged an exception:\n{log}"
        finally:
            stop_app(app, log_file)

    print("Passed: the app served a meeting ICS event with the expected metadata and left the saved transcript unchanged.")


if __name__ == "__main__":
    run()
