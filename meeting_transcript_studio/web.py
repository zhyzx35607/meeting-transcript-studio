"""Small loopback-only web application for local meeting transcription."""

from __future__ import annotations

import hashlib
import json
import math
import mimetypes
import os
import re
import shutil
import tempfile
import threading
import uuid
import zipfile
from datetime import date
from difflib import SequenceMatcher
from email.message import Message
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .action_items import (
    clear_items,
    create_item,
    delete_item,
    extract_candidates,
    filter_items,
    list_items,
    reanchor_items,
    rename_speaker_references,
    render_csv,
    render_markdown,
    update_item,
)
from .action_items.ical import export_ics
from .audio_quotes import (
    AudioQuoteError,
    map_segments_to_range,
    probe_duration,
    render_m4a_quote,
    render_quote_note,
)
from .chapter_markers import (
    add_marker,
    delete_marker,
    update_marker,
    validate_markers,
)
from .chapter_markers import (
    render_markdown as render_chapter_markdown,
)
from .decision_log import (
    clear_decisions,
    create_decision,
    delete_decision,
    list_decisions,
    reanchor_decisions,
    update_decision,
)
from .decision_log import (
    rename_speaker_references as rename_decision_speakers,
)
from .exporters import render_bilingual_subtitles, render_export, render_speaker_markdown
from .follow_up_draft import render_follow_up_draft
from .meeting_calendar_export import export_meeting_calendar
from .minutes_export import render_minutes_pdf
from .selected_audio_clips import (
    SelectedAudioClipError,
    SelectedClip,
    map_selected_segments,
    render_audio_interval_wav,
    render_selected_audio,
    render_selected_note,
)
from .speaker_colors import normalize_speaker_colors
from .speaker_labels import (
    filter_segments,
    list_speakers,
    summarize_segments_by_speaker,
    summarize_speakers,
)
from .speaker_names import merge_speakers, rename_speaker_segments, rename_speakers
from .speaker_stats import summarize_speaker_stats
from .subtitle_export import render_subtitles
from .subtitle_import import parse_subtitles
from .terminology_correction import (
    apply_selected_replacements,
    build_undo_patches,
    preview_replacements,
)
from .transcript_search import search_meetings, search_transcript
from .transcript_time_range import filter_segments_by_time_range
from .transcript_translation import TranslationError, translate_segments
from .transcription import (
    ModelPreparationError,
    model_configuration,
    transcribe_audio,
    transcription_stage_reporter,
)

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"
MAX_UPLOAD_SIZE = 2 * 1024 * 1024 * 1024
MAX_JSON_SIZE = 32 * 1024 * 1024
SUBTITLE_EXTENSIONS = {".srt", ".vtt"}
ALLOWED_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".m4a",
    ".mp4",
    ".mov",
    ".mkv",
    ".flac",
    ".ogg",
    ".webm",
    ".aac",
} | SUBTITLE_EXTENSIONS
READ_CHUNK_SIZE = 64 * 1024
MAX_QUOTE_PADDING_SECONDS = 5.0
MEDIA_FILENAME_PATTERN = re.compile(r"audio-[0-9a-f]{32}\.[a-z0-9]{2,5}\Z")
MEETING_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
TRANSCRIPTION_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
_TRANSCRIPTION_STATUS_LOCK = threading.RLock()


def _transcription_status_store(
    root_server: ThreadingHTTPServer,
) -> tuple[threading.RLock, dict[str, dict[str, object]]]:
    with _TRANSCRIPTION_STATUS_LOCK:
        lock = getattr(root_server, "transcription_status_lock", None)
        if lock is None:
            lock = threading.RLock()
            root_server.transcription_status_lock = lock
        statuses = getattr(root_server, "transcription_statuses", None)
        if statuses is None:
            statuses = {}
            root_server.transcription_statuses = statuses
        return lock, statuses


def _set_transcription_status(
    root_server: ThreadingHTTPServer,
    transcription_id: str,
    *,
    stage: str,
    model: str,
    model_path: str,
    message: str | None = None,
) -> None:
    lock, statuses = _transcription_status_store(root_server)
    with lock:
        statuses.pop(transcription_id, None)
        statuses[transcription_id] = {
            "request_id": transcription_id,
            "stage": stage,
            "model": model,
            "model_path": model_path,
            "message": message,
        }
        while len(statuses) > 256:
            statuses.pop(next(iter(statuses)))


def _transcription_retry_directory(root_server: ThreadingHTTPServer) -> Path:
    data_dir = Path(getattr(root_server, "data_dir", root_server.transcript_path.parent))
    return data_dir / "transcription-retries"


def _save_transcription_retry_upload(
    root_server: ThreadingHTTPServer,
    transcription_id: str,
    upload_path: Path,
    meeting_name: str,
) -> Path:
    directory = _transcription_retry_directory(root_server) / transcription_id
    directory.mkdir(parents=True, exist_ok=True)
    retained_path = directory / f"recording{upload_path.suffix.lower()}"
    temporary_path: Path | None = None
    metadata_path = directory / "request.json"
    metadata_temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=directory, prefix="recording-", delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            with upload_path.open("rb") as uploaded:
                shutil.copyfileobj(uploaded, temporary, length=READ_CHUNK_SIZE)
        os.replace(temporary_path, retained_path)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory, prefix="request-", delete=False
        ) as temporary:
            metadata_temporary_path = Path(temporary.name)
            json.dump({"meeting_name": meeting_name}, temporary, ensure_ascii=False)
            temporary.write("\n")
        os.replace(metadata_temporary_path, metadata_path)
    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        if metadata_temporary_path is not None:
            metadata_temporary_path.unlink(missing_ok=True)
        raise
    return retained_path


def _load_transcription_retry_upload(
    root_server: ThreadingHTTPServer, transcription_id: str
) -> tuple[Path, str] | None:
    directory = _transcription_retry_directory(root_server) / transcription_id
    metadata_path = directory / "request.json"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        meeting_name = metadata["meeting_name"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        return None
    if not isinstance(meeting_name, str) or not meeting_name:
        return None
    uploads = list(directory.glob("recording.*"))
    if len(uploads) != 1 or not uploads[0].is_file():
        return None
    return uploads[0], meeting_name


def _remove_transcription_retry_upload(
    root_server: ThreadingHTTPServer, transcription_id: str
) -> None:
    directory = _transcription_retry_directory(root_server) / transcription_id
    shutil.rmtree(directory, ignore_errors=True)


class _MeetingServerView:
    """Expose a request's selected meeting through the existing server interface."""

    def __init__(self, server: ThreadingHTTPServer, meeting_id: str, path: Path, lock: object):
        self._server = server
        self.meeting_id = meeting_id
        self.transcript_path = path
        self.transcript_lock = lock

    def __getattr__(self, name: str) -> object:
        return getattr(self._server, name)


def _finite_number(value: object) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _restore_file(path: Path, contents: bytes | None) -> None:
    if contents is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(contents)
        os.replace(temporary_path, path)
    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def _validated_undo_patches(
    value: object, undo_segments: list[dict[str, object]] | None
) -> list[dict[str, object]] | None:
    if value is None:
        return None
    if not isinstance(value, list) or undo_segments is None:
        raise TypeError("批量修正撤销记录格式无效")

    patches: list[dict[str, object]] = []
    for group in value:
        if not isinstance(group, dict):
            raise TypeError("批量修正撤销记录格式无效")
        segment_index = group.get("segment_index")
        after_text = group.get("after_text")
        items = group.get("patches")
        if (
            not isinstance(segment_index, int)
            or isinstance(segment_index, bool)
            or not 0 <= segment_index < len(undo_segments)
            or not isinstance(after_text, str)
            or not isinstance(items, list)
        ):
            raise TypeError("批量修正撤销记录格式无效")

        source_text = str(undo_segments[segment_index].get("text") or "")
        validated_items: list[dict[str, object]] = []
        for item in items:
            if not isinstance(item, dict):
                raise TypeError("批量修正撤销记录格式无效")
            after_start = item.get("after_start")
            after_end = item.get("after_end")
            source_start = item.get("source_start")
            before = item.get("before")
            if (
                not isinstance(after_start, int)
                or isinstance(after_start, bool)
                or not isinstance(after_end, int)
                or isinstance(after_end, bool)
                or not isinstance(source_start, int)
                or isinstance(source_start, bool)
                or not 0 <= after_start <= after_end <= len(after_text)
                or source_start < 0
                or not isinstance(before, str)
                or source_start + len(before) > len(source_text)
            ):
                raise TypeError("批量修正撤销记录格式无效")
            validated_items.append(
                {
                    "after_start": after_start,
                    "after_end": after_end,
                    "source_start": source_start,
                    "before": before,
                }
            )
        patches.append(
            {
                "segment_index": segment_index,
                "after_text": after_text,
                "patches": validated_items,
            }
        )
    return patches


def _map_unchanged_span(source: str, target: str, start: int, end: int) -> tuple[int, int] | None:
    """把未被后续编辑改动的源文本区间映射到当前文本。"""
    matcher = SequenceMatcher(a=source, b=target, autojunk=False)
    positions: list[tuple[int, int]] = []
    for source_start, target_start, size in matcher.get_matching_blocks():
        source_end = source_start + size
        if start == end:
            if size and source_start <= start <= source_end:
                position = target_start + start - source_start
                positions.append((position, position))
        elif source_start <= start and end <= source_end:
            offset = target_start - source_start
            return start + offset, end + offset
    if positions:
        return positions[0]
    if start == end and not source and not target:
        return 0, 0
    return None


def _undo_text_patches(current_text: str, after_text: str, patches: list[dict[str, object]]) -> str:
    mapped: list[tuple[int, int, int, str]] = []
    for patch in patches:
        span = _map_unchanged_span(
            after_text,
            current_text,
            int(patch["after_start"]),
            int(patch["after_end"]),
        )
        if span is not None:
            mapped.append((span[0], span[1], int(patch["source_start"]), str(patch["before"])))

    result = current_text
    for start, end, source_start, before in sorted(mapped, reverse=True):
        result = f"{result[:start]}{before}{result[end:]}"
    return result


def _invalidate_generated_topic_chapters(
    record: dict[str, object], segments: list[dict[str, object]]
) -> bool:
    previous_segments = record["segments"]
    previous_input = [
        (segment["start"], segment["end"], segment["text"]) for segment in previous_segments
    ]
    current_input = [(segment["start"], segment["end"], segment["text"]) for segment in segments]
    invalidated = record["topic_chapters_generated"] and previous_input != current_input
    if invalidated:
        record["topic_chapters"] = None
    return bool(invalidated)


class TranscriptRequestHandler(BaseHTTPRequestHandler):
    """Serve the app and its two JSON endpoints."""

    server_version = "MeetingTranscriptStudio/1.0"

    def _bind_meeting_context(self, meeting_id: str | None = None) -> None:
        root_server = getattr(self, "_base_server", self.server)
        self._base_server = root_server
        if meeting_id is None:
            query_values = parse_qs(urlsplit(self.path).query).get("meeting")
            if query_values:
                candidate = query_values[0]
            else:
                cookie = SimpleCookie()
                try:
                    cookie.load(self.headers.get("Cookie", ""))
                except (CookieError, TypeError):
                    cookie = SimpleCookie()
                cookie_value = cookie.get("MTS_MEETING_ID")
                candidate = cookie_value.value if cookie_value is not None else "legacy"
            meeting_id = candidate if candidate == "legacy" or MEETING_ID_PATTERN.fullmatch(candidate) else "legacy"

        data_dir = Path(getattr(root_server, "data_dir", root_server.transcript_path.parent))
        if meeting_id == "legacy":
            transcript_path = root_server.transcript_path
            lock = root_server.transcript_lock
        else:
            transcript_path = data_dir / "meetings" / meeting_id / "transcript.json"
            locks = getattr(root_server, "meeting_locks", None)
            if locks is None:
                locks = {}
                root_server.meeting_locks = locks
            with root_server.meeting_locks_lock:
                lock = locks.setdefault(meeting_id, threading.RLock())
        self.server = _MeetingServerView(root_server, meeting_id, transcript_path, lock)

    def _available_meeting_sources(self) -> list[tuple[str, Path]]:
        root_server = getattr(self, "_base_server", self.server)
        data_dir = Path(getattr(root_server, "data_dir", root_server.transcript_path.parent))
        sources: list[tuple[str, Path]] = []
        if root_server.transcript_path.is_file():
            sources.append(("legacy", root_server.transcript_path))
        meetings_dir = data_dir / "meetings"
        if meetings_dir.is_dir():
            for transcript_path in sorted(meetings_dir.glob("*/transcript.json")):
                meeting_id = transcript_path.parent.name
                if MEETING_ID_PATTERN.fullmatch(meeting_id):
                    sources.append((meeting_id, transcript_path))
        return sources

    def _set_meeting_cookie(self, meeting_id: str) -> None:
        self._meeting_cookie = meeting_id

    def _meeting_records(self) -> list[dict[str, object]]:
        previous_server = self.server
        records: list[dict[str, object]] = []
        try:
            for meeting_id, transcript_path in self._available_meeting_sources():
                self._bind_meeting_context(meeting_id)
                if not transcript_path.is_file():
                    continue
                with self.server.transcript_lock:
                    record = json.loads(transcript_path.read_text(encoding="utf-8"))
                if isinstance(record, list):
                    segments = self._searchable_segments(record)
                    speakers: list[str] = []
                    meeting_name = "未命名会议"
                    meeting_date = date.today().isoformat()
                elif isinstance(record, dict):
                    segments = self._searchable_segments(record.get("segments", []))
                    saved_speakers = record.get("speakers", [])
                    speakers = list_speakers(
                        segments,
                        saved_speakers if isinstance(saved_speakers, list) else [],
                    )
                    meeting_name = record.get("meeting_name", "未命名会议")
                    meeting_date = self._record_meeting_date(record.get("meeting_date"))
                else:
                    raise TypeError("已保存的转写记录格式无效")
                records.append(
                    {
                        "id": meeting_id,
                        "segments": segments,
                        "speakers": speakers,
                        "meeting_name": meeting_name,
                        "meeting_date": meeting_date,
                    }
                )
        finally:
            self.server = previous_server
        return records

    @staticmethod
    def _searchable_segments(value: object) -> list[dict[str, object]]:
        if not isinstance(value, list):
            raise TypeError("转写片段必须是列表")
        segments: list[dict[str, object]] = []
        for segment in value:
            if not isinstance(segment, dict):
                raise TypeError("转写片段格式无效")
            if not isinstance(segment.get("text"), str):
                raise TypeError("片段正文必须是文字")
            segments.append(dict(segment))
        return segments

    def _list_meetings(self) -> None:
        try:
            meetings = [
                {
                    "id": record["id"],
                    "meeting_name": record["meeting_name"],
                    "meeting_date": record["meeting_date"],
                    "speakers": record["speakers"],
                }
                for record in self._meeting_records()
            ]
            self._send_json(HTTPStatus.OK, {"meetings": meetings})
        except (OSError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"读取会议列表失败：{error}")

    def _select_meeting(self) -> None:
        try:
            request = self._read_json_request()
            meeting_id = request.get("meeting_id")
            if not isinstance(meeting_id, str):
                raise TypeError("会议 ID 无效")
            available_ids = {item[0] for item in self._available_meeting_sources()}
            if meeting_id not in available_ids:
                self._send_error(HTTPStatus.NOT_FOUND, "未找到该会议")
                return
            self._bind_meeting_context(meeting_id)
            self._set_meeting_cookie(meeting_id)
            self._send_json(HTTPStatus.OK, {"meeting_id": meeting_id})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"选择会议失败：{error}")

    def _search_all(self) -> None:
        try:
            request = self._read_json_request()
            query = request.get("query")
            meeting_id = request.get("meeting_id")
            date_from = request.get("date_from")
            date_to = request.get("date_to")
            speaker = request.get("speaker")
            if not isinstance(query, str):
                raise TypeError("请提供搜索关键词")
            if meeting_id is not None and not isinstance(meeting_id, str):
                raise TypeError("会议筛选格式无效")
            if date_from is not None and not isinstance(date_from, str):
                raise TypeError("开始日期格式无效")
            if date_to is not None and not isinstance(date_to, str):
                raise TypeError("结束日期格式无效")
            if speaker is not None and not isinstance(speaker, str):
                raise TypeError("发言人筛选格式无效")
            result = search_meetings(
                self._meeting_records(),
                query,
                meeting_id=meeting_id,
                date_from=date_from,
                date_to=date_to,
                speaker=speaker,
            )
            self._send_json(HTTPStatus.OK, result)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"跨会议搜索请求无效：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"跨会议搜索失败：{error}")

    def do_GET(self) -> None:
        self._bind_meeting_context()
        request_url = urlsplit(self.path)
        path = unquote(request_url.path)
        if path in {"/", "/index.html"}:
            self._serve_file(STATIC_DIR / "index.html")
            return
        if path == "/api/transcript":
            try:
                query_params = parse_qs(request_url.query, keep_blank_values=True)
                record = self._load_record()
                saved_segments = record["segments"]
                segments = saved_segments

                query_values = query_params.get("query")
                query = query_values[0] if query_values else ""
                if query:
                    matching_indices = {
                        result["segment_index"]
                        for result in search_transcript(saved_segments, query)["results"]
                    }
                    segments = [
                        segment
                        for index, segment in enumerate(segments)
                        if index in matching_indices
                    ]

                speaker_values = query_params.get("speaker")
                speaker_filter = speaker_values[0] if speaker_values else None
                if speaker_filter is not None:
                    segments = filter_segments(segments, speaker_filter)

                unlabeled_values = query_params.get("unlabeled")
                unlabeled = False
                if unlabeled_values:
                    unlabeled_value = unlabeled_values[0].strip().casefold()
                    if unlabeled_value in {"1", "true", "yes", "on"}:
                        unlabeled = True
                    elif unlabeled_value not in {"0", "false", "no", "off"}:
                        raise ValueError("unlabeled 参数值无效")
                if unlabeled:
                    if speaker_filter is not None and speaker_filter.strip():
                        raise ValueError("发言人筛选与未标注筛选不能同时使用")
                    segments = filter_segments(segments, "")

                time_range_requested = "start" in query_params or "end" in query_params
                if time_range_requested:
                    if "start" not in query_params or "end" not in query_params:
                        raise ValueError("起始时间和结束时间必须同时提供")
                    start_value = query_params["start"][0].strip()
                    end_value = query_params["end"][0].strip()
                    if not start_value:
                        raise ValueError("开始时间无效")
                    if not end_value:
                        raise ValueError("结束时间无效")
                    try:
                        start = float(start_value)
                    except (TypeError, ValueError, OverflowError) as error:
                        raise ValueError("开始时间无效") from error
                    try:
                        end = float(end_value)
                    except (TypeError, ValueError, OverflowError) as error:
                        raise ValueError("结束时间无效") from error
                    segments = filter_segments_by_time_range(segments, start, end)

                has_filter = bool(query or speaker_filter is not None or unlabeled or time_range_requested)
                summary_speakers = list_speakers(segments) if has_filter else record["speakers"]
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "segments": segments,
                        "speakers": record["speakers"],
                        "speaker_colors": record["speaker_colors"],
                        "speaker_summary": summarize_speakers(segments, summary_speakers),
                        "speaker_stats": summarize_speaker_stats(segments, summary_speakers),
                        "can_undo": record["undo_segments"] is not None,
                        "audio_available": (
                            (source_path := self._audio_source_path(record)) is not None
                            and source_path.is_file()
                        ),
                        "meeting_name": record["meeting_name"],
                        "meeting_id": self.server.meeting_id,
                    },
                )
            except (TypeError, ValueError) as error:
                self._send_error(HTTPStatus.BAD_REQUEST, f"转写筛选请求无效：{error}")
            return
        if path == "/api/transcription/status":
            values = parse_qs(request_url.query, keep_blank_values=True).get("id", [])
            transcription_id = values[0] if values else ""
            if not TRANSCRIPTION_ID_PATTERN.fullmatch(transcription_id):
                self._send_error(HTTPStatus.BAD_REQUEST, "转写请求编号无效")
                return
            root_server = self._base_server
            lock, statuses = _transcription_status_store(root_server)
            model_name, model_path = model_configuration()
            with lock:
                status = statuses.get(
                    transcription_id,
                    {
                        "request_id": transcription_id,
                        "stage": "idle",
                        "model": model_name,
                        "model_path": model_path,
                        "message": None,
                    },
                )
                response = dict(status)
            response["retry_available"] = (
                _load_transcription_retry_upload(root_server, transcription_id) is not None
            )
            self._send_json(HTTPStatus.OK, response)
            return
        if path == "/api/speaker-summary":
            record = self._load_record()
            self._send_json(
                HTTPStatus.OK,
                summarize_segments_by_speaker(record["segments"]),
            )
            return
        if path == "/api/meetings":
            self._list_meetings()
            return
        if path == "/api/minutes":
            record = self._load_record()
            self._send_json(
                HTTPStatus.OK,
                {
                    "meeting_name": record["meeting_name"],
                    "meeting_date": record["meeting_date"],
                    "summary": record["minutes_summary"],
                    "meeting_start_time": record["meeting_start_time"],
                    "meeting_duration_minutes": record["meeting_duration_minutes"],
                    "meeting_timezone": record["meeting_timezone"],
                    "segments": record["segments"],
                },
            )
            return
        if path == "/api/meeting-calendar/export":
            self._export_meeting_calendar(parse_qs(request_url.query, keep_blank_values=True))
            return
        if path == "/api/follow-up-draft":
            self._follow_up_draft()
            return
        if path == "/api/topic-chapters":
            self._topic_chapters()
            return
        if path == "/api/chapter-markers":
            self._list_chapter_markers()
            return
        if path == "/api/chapter-markers.md":
            self._export_chapter_markers()
            return
        if path == "/api/audio":
            self._serve_audio()
            return
        if path == "/api/action-items":
            self._list_action_items(parse_qs(request_url.query, keep_blank_values=True))
            return
        if path == "/api/decisions":
            self._list_decisions()
            return
        if path == "/api/action-items/export":
            self._export_action_items(parse_qs(request_url.query, keep_blank_values=True))
            return
        if path.startswith("/static/"):
            requested = (STATIC_DIR / path.removeprefix("/static/")).resolve()
            if requested != STATIC_DIR.resolve() and STATIC_DIR.resolve() not in requested.parents:
                self._send_error(HTTPStatus.NOT_FOUND, "未找到该文件")
                return
            self._serve_file(requested)
            return
        self._send_error(HTTPStatus.NOT_FOUND, "未找到该页面")

    def do_POST(self) -> None:
        self._bind_meeting_context()
        path = urlsplit(self.path).path
        if path == "/api/meetings/select":
            self._select_meeting()
        elif path == "/api/search/all":
            self._search_all()
        elif path == "/api/transcribe":
            self._transcribe()
        elif path == "/api/transcription/retry":
            self._retry_transcription()
        elif path == "/api/transcript/save":
            self._save_transcript()
        elif path == "/api/minutes/save":
            self._save_minutes()
        elif path == "/api/minutes/export":
            self._export_minutes()
        elif path == "/api/speakers/rename":
            self._rename_speakers()
        elif path == "/api/speakers/merge/preview":
            self._preview_speaker_merge()
        elif path == "/api/speakers/merge":
            self._merge_speakers()
        elif path == "/api/topic-chapters":
            self._save_topic_chapters()
        elif path == "/api/chapter-markers":
            self._create_chapter_marker()
        elif path == "/api/search":
            self._search()
        elif path == "/api/replace/preview":
            self._replace_preview()
        elif path == "/api/replace/apply":
            self._replace_apply()
        elif path == "/api/undo":
            self._undo()
        elif path == "/api/export":
            self._export()
        elif path == "/api/translate":
            self._translate()
        elif path == "/api/export/bilingual":
            self._export_bilingual()
        elif path == "/api/audio-quote":
            self._audio_quote()
        elif path == "/api/audio-quote/range-wav":
            self._audio_quote_range_wav()
        elif path == "/api/audio-quote/range-zip":
            self._audio_quote_range_zip()
        elif path == "/api/action-items":
            self._create_action_item()
        elif path == "/api/decisions":
            self._create_decision()
        elif path == "/api/decisions/reanchor":
            self._reanchor_decisions()
        elif path == "/api/action-items/suggest":
            self._suggest_action_items()
        elif path == "/api/action-items/reanchor":
            self._reanchor_action_items()
        else:
            self._send_error(HTTPStatus.NOT_FOUND, "未找到该接口")

    def do_PATCH(self) -> None:
        self._bind_meeting_context()
        path = unquote(urlsplit(self.path).path)
        marker_prefix = "/api/chapter-markers/"
        if path.startswith(marker_prefix):
            self._update_chapter_marker(path.removeprefix(marker_prefix))
            return
        prefix = "/api/action-items/"
        if path.startswith(prefix) and path != "/api/action-items/export":
            self._update_action_item(path.removeprefix(prefix))
            return
        prefix = "/api/decisions/"
        if path.startswith(prefix):
            self._update_decision(path.removeprefix(prefix))
            return
        self._send_error(HTTPStatus.NOT_FOUND, "未找到该接口")

    def do_DELETE(self) -> None:
        self._bind_meeting_context()
        path = unquote(urlsplit(self.path).path)
        marker_prefix = "/api/chapter-markers/"
        if path.startswith(marker_prefix):
            self._delete_chapter_marker(path.removeprefix(marker_prefix))
            return
        prefix = "/api/action-items/"
        if path.startswith(prefix) and path != "/api/action-items/export":
            self._delete_action_item(path.removeprefix(prefix))
            return
        prefix = "/api/decisions/"
        if path.startswith(prefix):
            self._delete_decision(path.removeprefix(prefix))
            return
        self._send_error(HTTPStatus.NOT_FOUND, "未找到该接口")

    def _action_items_path(self) -> Path:
        return self.server.transcript_path.with_name("action_items.json")

    def _follow_up_draft(self) -> None:
        try:
            with self.server.transcript_lock:
                record = self._load_record()
                items = list_items(self._action_items_path())
            self._send_json(
                HTTPStatus.OK,
                {"draft": render_follow_up_draft(record, items)},
            )
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"生成跟进邮件草稿失败：{error}")
        except OSError as error:
            self._send_error(
                HTTPStatus.INTERNAL_SERVER_ERROR, f"读取跟进邮件草稿失败：{error}"
            )

    def _decisions_path(self) -> Path:
        return self.server.transcript_path.with_name("decisions.json")

    def _list_decisions(self) -> None:
        try:
            with self.server.transcript_lock:
                decisions = list_decisions(self._decisions_path())
            self._send_json(HTTPStatus.OK, {"decisions": decisions})
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"读取决策记录失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"读取决策记录失败：{error}")

    def _create_decision(self) -> None:
        try:
            request = self._read_json_request()
            with self.server.transcript_lock:
                record = self._load_record()
                decision = create_decision(
                    self._decisions_path(), record["segments"], request
                )
            self._send_json(HTTPStatus.CREATED, {"decision": decision})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"创建决策记录失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存决策记录失败：{error}")

    def _update_decision(self, decision_id: str) -> None:
        try:
            if not decision_id or "/" in decision_id:
                raise ValueError("决策编号无效")
            request = self._read_json_request()
            with self.server.transcript_lock:
                decision = update_decision(self._decisions_path(), decision_id, request)
            self._send_json(HTTPStatus.OK, {"decision": decision})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"更新决策记录失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存决策记录失败：{error}")

    def _delete_decision(self, decision_id: str) -> None:
        try:
            if not decision_id or "/" in decision_id:
                raise ValueError("决策编号无效")
            with self.server.transcript_lock:
                decision = delete_decision(self._decisions_path(), decision_id)
            self._send_json(HTTPStatus.OK, {"decision": decision})
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"删除决策记录失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"删除决策记录失败：{error}")

    def _reanchor_decisions(self) -> None:
        try:
            request = self._read_json_request()
            with self.server.transcript_lock:
                record = self._load_record()
                decisions = reanchor_decisions(
                    self._decisions_path(), record["segments"], request.get("anchors")
                )
            self._send_json(HTTPStatus.OK, {"decisions": decisions})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"更新决策关联的原文位置失败：{error}")
        except OSError as error:
            self._send_error(
                HTTPStatus.INTERNAL_SERVER_ERROR, f"保存决策关联的原文位置失败：{error}"
            )

    def _list_action_items(self, query: dict[str, list[str]]) -> None:
        try:
            status = query.get("status", ["all"])[0]
            assignee = query.get("assignee", [None])[0]
            due_date = query.get("due_date", [None])[0]
            with self.server.transcript_lock:
                items = filter_items(
                    list_items(self._action_items_path()), status, assignee, due_date
                )
            self._send_json(HTTPStatus.OK, {"items": items})
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"读取行动项失败：{error}")

    def _create_action_item(self) -> None:
        try:
            request = self._read_json_request()
            segment_index = request.get("segment_index")
            selected_text = request.get("text")
            if selected_text is not None and not isinstance(selected_text, str):
                raise TypeError("行动项内容必须是文字")
            with self.server.transcript_lock:
                record = self._load_record()
                item = create_item(
                    self._action_items_path(),
                    record["segments"],
                    segment_index,
                    assignee=request.get("assignee", ""),
                    due_date=request.get("due_date", ""),
                    selected_text=selected_text,
                    source_text=request.get("source_text"),
                    char_start=request.get("char_start"),
                    char_end=request.get("char_end"),
                )
            self._send_json(HTTPStatus.CREATED, {"item": item})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"创建行动项失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存行动项失败：{error}")

    def _suggest_action_items(self) -> None:
        try:
            with self.server.transcript_lock:
                record = self._load_record()
                candidates = extract_candidates(record["segments"])
            self._send_json(HTTPStatus.OK, {"candidates": candidates})
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"生成行动项候选失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"生成行动项候选失败：{error}")

    def _update_action_item(self, item_id: str) -> None:
        try:
            if not item_id or "/" in item_id:
                raise ValueError("行动项编号无效")
            request = self._read_json_request()
            with self.server.transcript_lock:
                item = update_item(self._action_items_path(), item_id, request)
            self._send_json(HTTPStatus.OK, {"item": item})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"更新行动项失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存行动项失败：{error}")

    def _reanchor_action_items(self) -> None:
        try:
            request = self._read_json_request()
            with self.server.transcript_lock:
                record = self._load_record()
                items = reanchor_items(
                    self._action_items_path(), record["segments"], request.get("anchors")
                )
            self._send_json(HTTPStatus.OK, {"items": items})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"更新行动项关联的原文位置失败：{error}")
        except OSError as error:
            self._send_error(
                HTTPStatus.INTERNAL_SERVER_ERROR, f"保存行动项关联的原文位置失败：{error}"
            )

    def _delete_action_item(self, item_id: str) -> None:
        try:
            if not item_id or "/" in item_id:
                raise ValueError("行动项编号无效")
            with self.server.transcript_lock:
                item = delete_item(self._action_items_path(), item_id)
            self._send_json(HTTPStatus.OK, {"item": item})
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"删除行动项失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"删除行动项失败：{error}")

    def _export_action_items(self, query: dict[str, list[str]]) -> None:
        try:
            format_name = query.get("format", [""])[0]
            status = query.get("status", ["all"])[0]
            assignee = query.get("assignee", [None])[0]
            due_date = query.get("due_date", [None])[0]
            if format_name not in {"markdown", "csv", "ics"}:
                raise ValueError("行动项导出格式仅支持 Markdown、CSV 或日历 ICS")
            with self.server.transcript_lock:
                items = filter_items(
                    list_items(self._action_items_path()), status, assignee, due_date
                )
                meeting_title = str(self._load_record()["meeting_name"])
            if format_name == "ics":
                content = export_ics(items, meeting_title)
                exported_count = sum(
                    line == "BEGIN:VEVENT" for line in content.splitlines()
                )
                skipped_count = len(items) - exported_count
                filename = "会议行动项.ics"
                fallback_filename = "meeting-action-items.ics"
                content_type = "text/calendar; charset=utf-8"
            elif format_name == "markdown":
                content = render_markdown(items)
                filename = "会议行动项.md"
                fallback_filename = "meeting-action-items.md"
                content_type = "text/markdown; charset=utf-8"
            else:
                content = render_csv(items)
                filename = "会议行动项.csv"
                fallback_filename = "meeting-action-items.csv"
                content_type = "text/csv; charset=utf-8"
            encoded = content.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{fallback_filename}"; filename*=UTF-8\'\'{quote(filename)}',
            )
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if format_name == "ics":
                self.send_header("X-MTS-ICS-Skipped-Count", str(skipped_count))
                self.send_header("X-MTS-ICS-Exported-Count", str(exported_count))
            self.end_headers()
            self.wfile.write(encoded)
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"导出行动项失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"导出行动项失败：{error}")

    def _export_meeting_calendar(self, query: dict[str, list[str]]) -> None:
        try:
            format_name = query.get("format", ["ics"])[0]
            if format_name != "ics":
                raise ValueError("会议日历导出格式仅支持 ICS")
            with self.server.transcript_lock:
                record = self._load_record()
                source_url = (
                    f"http://{self.headers.get('Host', '')}/?meeting="
                    f"{quote(self.server.meeting_id)}"
                )
                content = export_meeting_calendar(record, source_url)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/calendar; charset=utf-8")
            self.send_header(
                "Content-Disposition",
                'attachment; filename="meeting-calendar.ics"; '
                f"filename*=UTF-8''{quote('会议日历.ics')}",
            )
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"导出会议日历失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"导出会议日历失败：{error}")

    def _transcribe(self) -> None:
        transcription_id = self.headers.get("X-MTS-Transcription-Id")
        if transcription_id is not None and not TRANSCRIPTION_ID_PATTERN.fullmatch(
            transcription_id
        ):
            self._send_error(HTTPStatus.BAD_REQUEST, "转写请求编号无效")
            return
        update_status = self._transcription_status_updater(transcription_id)
        update_status("receiving_upload", "正在接收上传文件。")
        try:
            content_length = self._content_length(MAX_UPLOAD_SIZE)
            with tempfile.TemporaryDirectory(prefix="meeting-upload-") as directory:
                upload_path, meeting_name = self._receive_upload(content_length, Path(directory))
                retained_path = None
                if transcription_id is not None:
                    retained_path = _save_transcription_retry_upload(
                        self._base_server, transcription_id, upload_path, meeting_name
                    )
                self._process_transcription_upload(
                    upload_path, meeting_name, transcription_id, retained_path
                )
        except ValueError as error:
            error_message = f"上传请求无效：{error}"
            update_status("failed", error_message)
            self._send_error(HTTPStatus.BAD_REQUEST, error_message)
        except OSError as error:
            error_message = f"无法保留上传文件供任务重试：{error}"
            update_status("failed", error_message)
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, error_message)

    def _transcription_status_updater(self, transcription_id: str | None):
        model_name, model_path = model_configuration()

        def update_status(
            stage: str,
            message: str | None = None,
            reported_model_path: str | None = None,
        ) -> None:
            if transcription_id is None:
                return
            _set_transcription_status(
                self._base_server,
                transcription_id,
                stage=stage,
                model=model_name,
                model_path=reported_model_path or model_path,
                message=message,
            )

        return update_status

    def _retry_transcription(self) -> None:
        values = parse_qs(urlsplit(self.path).query, keep_blank_values=True).get("id", [])
        transcription_id = values[0] if values else ""
        if not TRANSCRIPTION_ID_PATTERN.fullmatch(transcription_id):
            self._send_error(HTTPStatus.BAD_REQUEST, "转写任务编号无效")
            return
        root_server = self._base_server
        retained_upload = _load_transcription_retry_upload(root_server, transcription_id)
        if retained_upload is None:
            self._send_error(
                HTTPStatus.NOT_FOUND,
                "找不到此任务保留的上传文件，请重新选择音频创建新任务。",
            )
            return
        lock, statuses = _transcription_status_store(root_server)
        with lock:
            current_status = statuses.get(transcription_id)
            if current_status and current_status.get("stage") not in {"failed", "error"}:
                self._send_error(HTTPStatus.CONFLICT, "此任务当前未处于可重试的失败状态。")
                return
            model_name, model_path = model_configuration()
            statuses[transcription_id] = {
                "request_id": transcription_id,
                "stage": "upload_received",
                "model": model_name,
                "model_path": model_path,
                "message": "已找到原任务保留的上传文件，正在重新准备转写。",
            }
        upload_path, meeting_name = retained_upload
        self._process_transcription_upload(
            upload_path, meeting_name, transcription_id, upload_path
        )

    def _process_transcription_upload(
        self,
        upload_path: Path,
        meeting_name: str,
        transcription_id: str | None,
        retained_path: Path | None,
    ) -> None:
        update_status = self._transcription_status_updater(transcription_id)
        try:
            extension = upload_path.suffix.lower()
            if extension in SUBTITLE_EXTENSIONS:
                update_status("processing_subtitles", "正在读取字幕内容。")
                segments = parse_subtitles(upload_path.read_bytes(), extension.removeprefix("."))
                duration = None
            else:
                with transcription_stage_reporter(
                    lambda stage, reported_path: update_status(stage, None, reported_path)
                ):
                    segments = transcribe_audio(upload_path)
                duration = probe_duration(upload_path)
            segments = self._validated_segments(segments)
            root_server = self._base_server
            if hasattr(root_server, "data_dir"):
                meeting_id = uuid.uuid4().hex
                self._bind_meeting_context(meeting_id)
            else:
                meeting_id = self.server.meeting_id
            update_status("saving", "转写完成，正在保存会议记录。")
            source_name = None
            source_path = None
            if extension not in SUBTITLE_EXTENSIONS:
                source_name = f"audio-{uuid.uuid4().hex}{extension}"
                source_path = self.server.transcript_path.parent / source_name
                self._persist_media(upload_path, source_path)
            with self.server.transcript_lock:
                try:
                    previous_record = self._load_record()
                    previous_source = self._audio_source_path(previous_record)
                    paths = (
                        self.server.transcript_path,
                        self._action_items_path(),
                        self._decisions_path(),
                    )
                    originals = {
                        path: path.read_bytes() if path.exists() else None for path in paths
                    }
                except (OSError, TypeError, ValueError):
                    if source_path is not None:
                        source_path.unlink(missing_ok=True)
                    raise
                record = {
                    "segments": segments,
                    "chapter_markers": [],
                    "topic_chapters": None,
                    "topic_chapters_generated": True,
                    "speakers": list_speakers(segments),
                    "speaker_colors": {},
                    "undo_segments": None,
                    "undo_patches": None,
                    "audio_source": source_name,
                    "audio_duration": duration,
                    "meeting_name": meeting_name,
                    "meeting_date": date.today().isoformat(),
                }
                try:
                    self._save_record(record)
                    clear_items(self._action_items_path())
                    clear_decisions(self._decisions_path())
                except (OSError, TypeError, ValueError):
                    for path, contents in originals.items():
                        _restore_file(path, contents)
                    if source_path is not None:
                        source_path.unlink(missing_ok=True)
                    raise
                if previous_source is not None and previous_source != source_path:
                    previous_source.unlink(missing_ok=True)
            if hasattr(self._base_server, "data_dir"):
                self._set_meeting_cookie(meeting_id)
            if retained_path is not None:
                _remove_transcription_retry_upload(self._base_server, transcription_id)
            update_status("completed", "转写和保存已完成。")
            response_payload = {
                "segments": segments,
                "speakers": record["speakers"],
                "speaker_colors": record["speaker_colors"],
                "speaker_summary": summarize_speakers(segments, record["speakers"]),
                "speaker_stats": summarize_speaker_stats(segments, record["speakers"]),
                "audio_available": source_path is not None,
                "meeting_name": meeting_name,
                "meeting_id": meeting_id,
            }
            if transcription_id is not None:
                response_payload["transcription_id"] = transcription_id
            self._send_json(
                HTTPStatus.OK,
                response_payload,
            )
        except AudioQuoteError as error:
            update_status("failed", str(error))
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        except ValueError as error:
            update_status("failed", str(error))
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        except ModelPreparationError as error:
            update_status("failed", str(error), error.model_path)
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(error))
        # Model and decoder exceptions vary across native dependencies.
        except Exception as error:  # noqa: BLE001
            error_message = f"转写失败：{error}"
            update_status("failed", error_message, getattr(error, "model_path", None))
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, error_message)

    def _save_transcript(self) -> None:
        try:
            request = self._read_json_request()
            segments = self._validated_segments(request.get("segments"))
            speakers = self._validated_speakers(request.get("speakers", []))
            speakers = list_speakers(segments, speakers)
            with self.server.transcript_lock:
                record = self._load_record()
                topic_chapters_invalidated = _invalidate_generated_topic_chapters(record, segments)
                speaker_colors = normalize_speaker_colors(
                    request.get("speaker_colors", record["speaker_colors"]), speakers
                )
                record["segments"] = segments
                record["speakers"] = speakers
                record["speaker_colors"] = speaker_colors
                self._save_record(record)
            self._send_json(
                HTTPStatus.OK,
                {
                    "segments": segments,
                    "speakers": speakers,
                    "speaker_colors": speaker_colors,
                    "speaker_summary": summarize_speakers(segments, speakers),
                    "speaker_stats": summarize_speaker_stats(segments, speakers),
                    "topic_chapters_invalidated": topic_chapters_invalidated,
                },
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"保存请求无效：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存失败：{error}")

    def _save_minutes(self) -> None:
        try:
            request = self._read_json_request()
            meeting_name = request.get("meeting_name")
            meeting_date = request.get("meeting_date")
            summary = request.get("summary")
            if not isinstance(meeting_name, str) or not meeting_name.strip():
                raise ValueError("会议名称不能为空")
            if len(meeting_name.strip()) > 200:
                raise ValueError("会议名称不能超过 200 个字符")
            if not isinstance(meeting_date, str):
                raise TypeError("会议日期格式无效")
            meeting_date = meeting_date.strip()
            if meeting_date:
                try:
                    date.fromisoformat(meeting_date)
                except ValueError as error:
                    raise ValueError("会议日期格式应为 YYYY-MM-DD") from error
            if not isinstance(summary, str):
                raise TypeError("会议摘要必须是文字")
            if len(summary) > 30000:
                raise ValueError("会议摘要不能超过 30000 个字符")

            calendar_values: dict[str, object] = {}
            if "meeting_start_time" in request:
                calendar_values["meeting_start_time"] = self._validated_meeting_start_time(
                    request["meeting_start_time"]
                )
            if "meeting_duration_minutes" in request:
                calendar_values["meeting_duration_minutes"] = self._validated_meeting_duration(
                    request["meeting_duration_minutes"]
                )
            if "meeting_timezone" in request:
                calendar_values["meeting_timezone"] = self._validated_meeting_timezone(
                    request["meeting_timezone"]
                )

            with self.server.transcript_lock:
                record = self._load_record()
                record["meeting_name"] = meeting_name.strip()
                record["meeting_date"] = meeting_date
                record["minutes_summary"] = summary.strip()
                record.update(calendar_values)
                self._save_record(record)
            self._send_json(
                HTTPStatus.OK,
                {
                    "meeting_name": record["meeting_name"],
                    "meeting_date": record["meeting_date"],
                    "summary": record["minutes_summary"],
                    "meeting_start_time": record["meeting_start_time"],
                    "meeting_duration_minutes": record["meeting_duration_minutes"],
                    "meeting_timezone": record["meeting_timezone"],
                },
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"纪要保存失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"纪要保存失败：{error}")

    @staticmethod
    def _validated_meeting_start_time(value: object) -> str:
        if not isinstance(value, str):
            raise TypeError("会议开始时间格式无效")
        value = value.strip()
        if not re.fullmatch(r"\d{2}:\d{2}", value):
            raise ValueError("会议开始时间格式应为 HH:MM")
        hour, minute = (int(part) for part in value.split(":"))
        if hour > 23 or minute > 59:
            raise ValueError("会议开始时间应为 00:00 至 23:59")
        return value

    @staticmethod
    def _validated_meeting_duration(value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise TypeError("会议时长必须是整数分钟")
        if value <= 0:
            raise ValueError("会议时长必须大于 0 分钟")
        return value

    @staticmethod
    def _validated_meeting_timezone(value: object) -> str:
        if not isinstance(value, str):
            raise TypeError("会议时区格式无效")
        value = value.strip()
        if not value:
            raise ValueError("会议时区不能为空")
        return value

    def _export_minutes(self) -> None:
        try:
            request = self._read_json_request()
            show_speakers = request.get("show_speakers", True)
            show_timestamps = request.get("show_timestamps", True)
            include_transcript = request.get("include_transcript", True)
            if not all(
                isinstance(value, bool)
                for value in (show_speakers, show_timestamps, include_transcript)
            ):
                raise TypeError("段落显示选项必须是布尔值")
            with self.server.transcript_lock:
                record = self._load_record()
            pdf = render_minutes_pdf(
                str(record["meeting_name"]),
                record["segments"] if include_transcript else [],
                str(record["minutes_summary"]),
                show_speakers=show_speakers,
                show_timestamps=show_timestamps,
                meeting_date=record["meeting_date"] or None,
            )
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/pdf")
            self.send_header(
                "Content-Disposition",
                "attachment; filename=meeting-minutes.pdf; "
                f"filename*=UTF-8''{quote(str(record['meeting_name']) + ' 会议纪要.pdf')}",
            )
            self.send_header("Content-Length", str(len(pdf)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(pdf)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"PDF 导出失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"PDF 导出失败：{error}")

    def _rename_speakers(self) -> None:
        try:
            request = self._read_json_request()
            renames = self._validated_speaker_renames(request.get("renames"))
            with self.server.transcript_lock:
                record = self._load_record()
                segments, speakers = rename_speakers(
                    record["segments"], record["speakers"], renames
                )
                action_items_path = self._action_items_path()
                decisions_path = self._decisions_path()
                paths = (self.server.transcript_path, action_items_path, decisions_path)
                originals = {
                    path: path.read_bytes() if path.exists() else None for path in paths
                }

                record["segments"] = segments
                record["speakers"] = speakers
                if record["undo_segments"] is not None:
                    record["undo_segments"] = rename_speaker_segments(
                        record["undo_segments"], renames
                    )
                record["speaker_colors"] = normalize_speaker_colors(
                    {
                        renames.get(name, name): color
                        for name, color in record["speaker_colors"].items()
                    },
                    speakers,
                )
                try:
                    items = rename_speaker_references(action_items_path, renames)
                    decisions = rename_decision_speakers(decisions_path, renames)
                    self._save_record(record)
                except (OSError, TypeError, ValueError):
                    for path, contents in originals.items():
                        _restore_file(path, contents)
                    raise

            self._send_json(
                HTTPStatus.OK,
                {
                    "segments": segments,
                    "speakers": speakers,
                    "speaker_colors": record["speaker_colors"],
                    "speaker_summary": summarize_speakers(segments, speakers),
                    "speaker_stats": summarize_speaker_stats(segments, speakers),
                    "action_items": items,
                    "decisions": decisions,
                },
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"发言人改名失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存发言人改名失败：{error}")

    def _preview_speaker_merge(self) -> None:
        try:
            request = self._read_json_request()
            source, target = self._validated_speaker_merge(request)
            with self.server.transcript_lock:
                record = self._load_record()
                _segments, _ = merge_speakers(
                    record["segments"], record["speakers"], source, target
                )
                affected_segments = [
                    {
                        "index": index,
                        "start": segment.get("start"),
                        "end": segment.get("end"),
                        "text": segment.get("text", ""),
                        "speaker": segment.get("speaker"),
                    }
                    for index, segment in enumerate(record["segments"])
                    if segment.get("speaker") == source
                ]
                source_stats = next(
                    row
                    for row in summarize_speaker_stats(
                        record["segments"], record["speakers"]
                    )
                    if row["speaker"] == source
                )
                preview_token = self._speaker_merge_fingerprint(record, source, target)
            self._send_json(
                HTTPStatus.OK,
                {
                    "source": source,
                    "target": target,
                    "preview_token": preview_token,
                    "affected_segments": affected_segments,
                    "count": source_stats["count"],
                    "duration_seconds": source_stats["duration_seconds"],
                },
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"合并预览请求无效：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"读取合并预览失败：{error}")

    def _merge_speakers(self) -> None:
        try:
            request = self._read_json_request()
            source, target = self._validated_speaker_merge(request)
            preview_token = request.get("preview_token")
            if not isinstance(preview_token, str) or not preview_token:
                raise ValueError("请先预览合并内容")
            with self.server.transcript_lock:
                record = self._load_record()
                if preview_token != self._speaker_merge_fingerprint(record, source, target):
                    self._send_error(
                        HTTPStatus.CONFLICT,
                        "会议内容在预览后已变化，请重新预览合并内容。",
                    )
                    return

                segments, speakers = merge_speakers(
                    record["segments"], record["speakers"], source, target
                )
                action_items_path = self._action_items_path()
                decisions_path = self._decisions_path()
                paths = (self.server.transcript_path, action_items_path, decisions_path)
                originals = {
                    path: path.read_bytes() if path.exists() else None for path in paths
                }

                record["segments"] = segments
                record["speakers"] = speakers
                if record["undo_segments"] is not None:
                    record["undo_segments"] = rename_speaker_segments(
                        record["undo_segments"], {source: target}
                    )
                colors = record["speaker_colors"]
                merged_colors = {
                    name: color for name, color in colors.items() if name != source
                }
                if target not in merged_colors and source in colors:
                    merged_colors[target] = colors[source]
                record["speaker_colors"] = normalize_speaker_colors(
                    merged_colors, speakers
                )
                try:
                    items = rename_speaker_references(
                        action_items_path, {source: target}
                    )
                    decisions = rename_decision_speakers(
                        decisions_path, {source: target}
                    )
                    self._save_record(record)
                except (OSError, TypeError, ValueError):
                    for path, contents in originals.items():
                        _restore_file(path, contents)
                    raise

            self._send_json(
                HTTPStatus.OK,
                {
                    "segments": segments,
                    "speakers": speakers,
                    "speaker_colors": record["speaker_colors"],
                    "speaker_summary": summarize_speakers(segments, speakers),
                    "speaker_stats": summarize_speaker_stats(segments, speakers),
                    "action_items": items,
                    "decisions": decisions,
                },
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"发言人合并失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存发言人合并失败：{error}")

    @staticmethod
    def _validated_speaker_merge(request: dict[str, object]) -> tuple[str, str]:
        source = request.get("source")
        target = request.get("target")
        if not isinstance(source, str) or not isinstance(target, str):
            raise TypeError("发言人和目标发言人必须是文字")
        source = source.strip()
        target = target.strip()
        if not source or not target:
            raise ValueError("请选择要合并的发言人和目标发言人")
        if source == target:
            raise ValueError("要合并的发言人与目标发言人不能相同")
        return source, target

    def _speaker_merge_fingerprint(
        self, record: dict[str, object], source: str, target: str
    ) -> str:
        snapshot = {
            "meeting_id": self.server.meeting_id,
            "source": source,
            "target": target,
            "segments": record["segments"],
            "speakers": record["speakers"],
            "speaker_colors": record["speaker_colors"],
            "undo_segments": record["undo_segments"],
        }
        serialized = json.dumps(
            snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(serialized).hexdigest()

    def _topic_chapters(self) -> None:
        try:
            with self.server.transcript_lock:
                record = self._load_record()
                chapters = record["topic_chapters"]
                if chapters is None and record["segments"]:
                    from .topic_chapters import generate_chapters

                    chapters = self._validated_topic_chapters(
                        generate_chapters(record["segments"]), record
                    )
                    record["topic_chapters"] = chapters
                    record["topic_chapters_generated"] = True
                    self._save_record(record)
                if chapters is None:
                    chapters = []
            self._send_json(HTTPStatus.OK, {"chapters": chapters})
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"读取议题章节失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存议题章节失败：{error}")

    def _save_topic_chapters(self) -> None:
        try:
            request = self._read_json_request()
            with self.server.transcript_lock:
                record = self._load_record()
                chapters = self._validated_topic_chapters(request.get("chapters"), record)
                record["topic_chapters"] = chapters
                record["topic_chapters_generated"] = False
                self._save_record(record)
            self._send_json(HTTPStatus.OK, {"chapters": chapters})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"议题章节无效：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存议题章节失败：{error}")

    def _list_chapter_markers(self) -> None:
        try:
            with self.server.transcript_lock:
                record = self._load_record()
                markers = record["chapter_markers"]
            self._send_json(HTTPStatus.OK, {"markers": markers})
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"读取会议章节失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"读取会议章节失败：{error}")

    def _create_chapter_marker(self) -> None:
        try:
            request = self._read_json_request()
            with self.server.transcript_lock:
                record = self._load_record()
                before_ids = {marker["id"] for marker in record["chapter_markers"]}
                markers = add_marker(
                    record["chapter_markers"],
                    request.get("title"),
                    request.get("time"),
                    duration=self._chapter_marker_duration(record),
                )
                marker = next(item for item in markers if item["id"] not in before_ids)
                record["chapter_markers"] = markers
                self._save_record(record)
            self._send_json(HTTPStatus.CREATED, {"marker": marker, "markers": markers})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"创建会议章节失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存会议章节失败：{error}")

    def _update_chapter_marker(self, marker_id: str) -> None:
        try:
            if not marker_id or "/" in marker_id:
                raise ValueError("章节编号无效")
            request = self._read_json_request()
            with self.server.transcript_lock:
                record = self._load_record()
                markers = update_marker(
                    record["chapter_markers"],
                    marker_id,
                    title=request.get("title") if "title" in request else None,
                    timestamp=request.get("time") if "time" in request else None,
                    duration=self._chapter_marker_duration(record),
                )
                marker = next(item for item in markers if item["id"] == marker_id)
                record["chapter_markers"] = markers
                self._save_record(record)
            self._send_json(HTTPStatus.OK, {"marker": marker, "markers": markers})
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"更新会议章节失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存会议章节失败：{error}")

    def _delete_chapter_marker(self, marker_id: str) -> None:
        try:
            if not marker_id or "/" in marker_id:
                raise ValueError("章节编号无效")
            with self.server.transcript_lock:
                record = self._load_record()
                deleted = next(
                    (item for item in record["chapter_markers"] if item["id"] == marker_id),
                    None,
                )
                markers = delete_marker(record["chapter_markers"], marker_id)
                record["chapter_markers"] = markers
                self._save_record(record)
            self._send_json(HTTPStatus.OK, {"marker": deleted, "markers": markers})
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"删除会议章节失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存会议章节失败：{error}")

    def _export_chapter_markers(self) -> None:
        try:
            with self.server.transcript_lock:
                record = self._load_record()
                content = render_chapter_markdown(
                    record["chapter_markers"], self._chapter_marker_duration(record)
                )
            encoded = content.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="meeting-chapters.md"')
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(encoded)
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"导出会议章节失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"导出会议章节失败：{error}")

    @staticmethod
    def _chapter_marker_duration(record: dict[str, object]) -> float | None:
        duration = _finite_number(record.get("audio_duration"))
        if duration is not None:
            return duration
        segment_end = max(
            (_finite_number(segment.get("end")) or 0.0 for segment in record["segments"]),
            default=0.0,
        )
        return segment_end or None

    @staticmethod
    def _validated_topic_chapters(
        value: object, record: dict[str, object]
    ) -> list[dict[str, object]]:
        if not isinstance(value, list):
            raise TypeError("议题章节必须是列表")
        segments = record["segments"]
        latest_segment_end = max((float(segment["end"]) for segment in segments), default=0.0)
        duration = _finite_number(record.get("audio_duration")) or latest_segment_end
        chapters: list[dict[str, object]] = []
        for chapter in value:
            if not isinstance(chapter, dict):
                raise TypeError("议题章节格式无效")
            title = chapter.get("title")
            start = _finite_number(chapter.get("start"))
            end = _finite_number(chapter.get("end"))
            if not isinstance(title, str) or not title.strip():
                raise TypeError("章节标题不能为空")
            if start is None or end is None or start < 0 or end <= start:
                raise ValueError("章节起止时间无效")
            if duration > 0 and end > duration + 0.1:
                raise ValueError("章节时间超出录音长度")
            if chapters and start < float(chapters[-1]["end"]):
                raise ValueError("议题章节必须按时间顺序排列且不能重叠")
            chapters.append({**chapter, "title": title.strip(), "start": start, "end": end})
        return chapters

    def _search(self) -> None:
        try:
            request = self._read_json_request()
            query = request.get("query")
            if not isinstance(query, str):
                raise TypeError("请提供搜索关键词")
            result = search_transcript(
                self._load_record()["segments"],
                query,
                speaker=request.get("speaker"),
                unlabeled=request.get("unlabeled", False),
            )
            self._send_json(HTTPStatus.OK, result)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"搜索请求无效：{error}")

    def _replace_preview(self) -> None:
        try:
            request = self._read_json_request()
            find_text, replacement_text = self._replacement_terms(request)
            segments = (
                self._validated_segments(request["segments"])
                if "segments" in request
                else self._load_record()["segments"]
            )
            result = preview_replacements(
                segments, find_text, replacement_text
            )
            self._send_json(HTTPStatus.OK, result)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"查找替换请求无效：{error}")

    def _replace_apply(self) -> None:
        try:
            request = self._read_json_request()
            find_text, replacement_text = self._replacement_terms(request)
            selected_ids = request.get("selected")
            if not isinstance(selected_ids, list) or not all(
                isinstance(match_id, str) for match_id in selected_ids
            ):
                raise ValueError("请选择要修正的匹配项")
            selected_ids = list(dict.fromkeys(selected_ids))
            with self.server.transcript_lock:
                record = self._load_record()
                matches = preview_replacements(record["segments"], find_text, replacement_text)[
                    "matches"
                ]
                valid_ids = {match["id"] for match in matches}
                if any(match_id not in valid_ids for match_id in selected_ids):
                    raise ValueError("所选匹配项已过期，请重新预览")
                updated = apply_selected_replacements(
                    record["segments"], find_text, replacement_text, selected_ids
                )
                if selected_ids:
                    undo_patches = build_undo_patches(
                        record["segments"],
                        matches,
                        selected_ids,
                        replacement_text,
                        updated,
                    )
                    record["undo_segments"] = record["segments"]
                    record["undo_patches"] = undo_patches
                    topic_chapters_invalidated = _invalidate_generated_topic_chapters(
                        record, updated
                    )
                    record["segments"] = updated
                    self._save_record(record)
                else:
                    topic_chapters_invalidated = False
            self._send_json(
                HTTPStatus.OK,
                {
                    "segments": updated,
                    "replaced": len(selected_ids),
                    "topic_chapters_invalidated": topic_chapters_invalidated,
                },
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"应用修正失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"应用修正失败：{error}")

    def _undo(self) -> None:
        try:
            with self.server.transcript_lock:
                record = self._load_record()
                previous = record.get("undo_segments")
                if previous is None:
                    self._send_json(
                        HTTPStatus.OK,
                        {"segments": record["segments"], "undone": False},
                    )
                    return

                patches = record.get("undo_patches")
                if patches is None:
                    # 兼容只保存了旧版整片段撤销快照的转写记录。
                    updated_segments = previous
                else:
                    segments = [dict(segment) for segment in record["segments"]]
                    for group in patches:
                        segment_index = int(group["segment_index"])
                        if segment_index >= len(segments) or segment_index >= len(previous):
                            continue
                        current = segments[segment_index]
                        source = previous[segment_index]
                        if (
                            current.get("start") != source.get("start")
                            or current.get("end") != source.get("end")
                            or str(current.get("speaker") or "") != str(source.get("speaker") or "")
                        ):
                            continue
                        current["text"] = _undo_text_patches(
                            str(current.get("text") or ""),
                            str(group["after_text"]),
                            group["patches"],
                        )
                    updated_segments = segments

                topic_chapters_invalidated = _invalidate_generated_topic_chapters(
                    record, updated_segments
                )
                record["segments"] = updated_segments

                record["undo_segments"] = None
                record["undo_patches"] = None
                self._save_record(record)
            self._send_json(
                HTTPStatus.OK,
                {
                    "segments": record["segments"],
                    "undone": True,
                    "topic_chapters_invalidated": topic_chapters_invalidated,
                },
            )
        except (TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"撤销修正失败：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"撤销修正失败：{error}")

    def _export(self) -> None:
        try:
            request = self._read_json_request()
            format_name = request.get("format")
            if format_name == "md":
                format_name = "markdown"
            action_items = []
            filter_request = any(
                key in request for key in ("query", "speaker", "unlabeled", "start", "end")
            )
            time_range_requested = "start" in request or "end" in request
            if time_range_requested and not ("start" in request and "end" in request):
                raise ValueError("起始时间和结束时间必须同时提供")
            query = request.get("query", "")
            if not isinstance(query, str):
                raise TypeError("搜索关键词必须是字符串")
            query = query.strip()
            requested_speaker = request.get("speaker")
            speaker_export = "speaker" in request
            speaker: str | None = None
            speaker_filename: str | None = None
            unlabeled = request.get("unlabeled", False)
            if not isinstance(unlabeled, bool):
                raise TypeError("未标注筛选必须是布尔值")
            if speaker_export:
                if not isinstance(requested_speaker, str) or not requested_speaker.strip():
                    raise ValueError("请指定要导出的发言人姓名")
                speaker = requested_speaker.strip()
                try:
                    speaker.encode("utf-8")
                except UnicodeEncodeError as error:
                    raise ValueError("发言人姓名包含无效字符，请重新选择") from error
            filtered_export = filter_request
            if filtered_export:
                if not query and speaker is None and not unlabeled and not time_range_requested:
                    raise ValueError("请至少指定一个有效的筛选条件")
                if speaker is not None and unlabeled:
                    raise ValueError("发言人筛选与未标注筛选不能同时使用")
                if format_name not in {"txt", "markdown", "srt", "vtt"}:
                    raise ValueError(
                        "按筛选条件导出仅支持 TXT、Markdown、SRT 或 WebVTT 格式，请选择有效格式"
                    )

                record = self._load_record()
                saved_segments = record["segments"]
                if not saved_segments:
                    raise ValueError("没有已保存的转写片段，请先保存转写后再导出")
                actual_speakers = {
                    segment["speaker"].strip()
                    for segment in saved_segments
                    if isinstance(segment.get("speaker"), str) and segment["speaker"].strip()
                }
                if speaker is not None and not actual_speakers:
                    raise ValueError(
                        "当前转写没有发言人标注，无法按发言人导出，请先标注发言人"
                    )
                if speaker is not None and speaker not in actual_speakers:
                    raise ValueError("未找到该发言人的转写片段，请检查姓名后重试")

                matching_indices = None
                if query:
                    matches = search_transcript(saved_segments, query)["results"]
                    matching_indices = {
                        result["segment_index"] for result in matches
                    }
                segments = []
                for index, segment in enumerate(saved_segments):
                    segment_speaker = segment.get("speaker")
                    segment_speaker = (
                        segment_speaker.strip()
                        if isinstance(segment_speaker, str)
                        else ""
                    )
                    if speaker is not None and segment_speaker != speaker:
                        continue
                    if unlabeled and segment_speaker:
                        continue
                    if matching_indices is not None and index not in matching_indices:
                        continue
                    segments.append(segment)
                if time_range_requested:
                    segments = filter_segments_by_time_range(
                        segments, request["start"], request["end"]
                    )
                if not segments:
                    if time_range_requested:
                        raise ValueError(
                            "指定时间范围内没有找到符合条件的转写片段，请调整时间或筛选条件后重试"
                        )
                    raise ValueError("没有找到符合筛选条件的转写片段，请检查关键词和筛选条件后重试")

                if speaker is not None:
                    safe_speaker = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]+', "_", speaker)
                    safe_speaker = safe_speaker.strip(" .")[:120].rstrip(" .") or "speaker"
                    extension = {
                        "markdown": "md",
                        "srt": "srt",
                        "vtt": "vtt",
                    }.get(format_name, "txt")
                    speaker_filename = f"{safe_speaker}-transcript.{extension}"
            else:
                with self.server.transcript_lock:
                    record = self._load_record()
                    if format_name == "markdown":
                        action_items = list_items(self._action_items_path())
                segments = record["segments"]
                if not segments:
                    segments = self._validated_segments(request.get("segments", []))
            if format_name not in {"markdown", "txt", "srt", "vtt", "json", "html"}:
                raise ValueError("请提供转写片段和有效的导出格式")
            if format_name in {"srt", "vtt"}:
                self._validate_subtitle_export_segments(segments)
            export_content = (
                {**record, "segments": segments}
                if not speaker_export and format_name in {"html", "markdown"}
                else segments
            )
            content = (
                render_speaker_markdown(segments, speaker)
                if speaker_export and format_name == "markdown"
                else render_export(export_content, format_name)
            )
            if action_items:
                content = f"{content.rstrip()}\n\n#{render_markdown(action_items)}"
            suffix = "md" if format_name == "markdown" else format_name
            filename = f"transcript.{suffix}"
            self.send_response(HTTPStatus.OK)
            content_types = {
                "markdown": "text/markdown; charset=utf-8",
                "txt": "text/plain; charset=utf-8",
                "srt": "application/x-subrip; charset=utf-8",
                "vtt": "text/vtt; charset=utf-8",
                "json": "application/json; charset=utf-8",
                "html": "text/html; charset=utf-8",
            }
            self.send_header("Content-Type", content_types[format_name])
            if speaker_filename is not None:
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="speaker-transcript.{speaker_filename.rsplit(".", 1)[-1]}"; '
                    f"filename*=UTF-8''{quote(speaker_filename, safe='')}",
                )
            else:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(content.encode("utf-8"))))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content.encode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"导出请求无效：{error}")
        # Keep unexpected exporter failures in a readable HTTP response.
        except Exception as error:  # noqa: BLE001
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"导出失败：{error}")

    def _translate(self) -> None:
        try:
            request = self._read_json_request()
            segments = self._validated_segments(request.get("segments"))
            if not segments:
                raise ValueError("请先选择要翻译的片段")
            source_language = request.get("source_language", "zh-CN")
            target_language = request.get("target_language")
            if not isinstance(source_language, str) or not isinstance(target_language, str):
                raise TypeError("请提供源语言和目标语言")
            translations = translate_segments(segments, target_language, source_language)
            self._send_json(HTTPStatus.OK, {"translations": translations})
        except TranslationError as error:
            self._send_error(HTTPStatus.BAD_GATEWAY, f"翻译失败：{error}")
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"翻译请求无效：{error}")

    def _export_bilingual(self) -> None:
        try:
            request = self._read_json_request()
            segments = self._validated_segments(request.get("segments", []))
            format_name = request.get("format", "srt")
            if format_name not in {"srt", "vtt"}:
                raise ValueError("双语字幕仅支持 SRT 或 VTT")
            self._validate_subtitle_export_segments(segments)
            content = render_bilingual_subtitles(segments, format_name)
            filename = f"transcript-bilingual.{format_name}"
            encoded = content.encode("utf-8")
            content_type = (
                "application/x-subrip; charset=utf-8"
                if format_name == "srt"
                else "text/vtt; charset=utf-8"
            )
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(encoded)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"双语字幕导出失败：{error}")

    def _audio_quote(self) -> None:
        try:
            request = self._read_json_request()
            format_name = request.get("format", "m4a")
            if format_name not in {"m4a", "note"}:
                raise ValueError("摘录格式仅支持 M4A 音频或 Markdown 文字说明")
            before = self._quote_padding(request.get("before_seconds", 0), "起点")
            after = self._quote_padding(request.get("after_seconds", 0), "终点")
            indices = request.get("selected_indices")
            legacy_range: tuple[int, int] | None = None
            if indices is None:
                # 兼容旧版界面发来的连续片段范围。
                start_index = request.get("start_index", request.get("segment_index"))
                end_index = request.get("end_index", start_index)
                if (
                    not isinstance(start_index, int)
                    or isinstance(start_index, bool)
                    or not isinstance(end_index, int)
                    or isinstance(end_index, bool)
                    or end_index < start_index
                ):
                    raise ValueError("请选择有效的转写片段。")
                indices = list(range(start_index, end_index + 1))
                legacy_range = (start_index, end_index)
            if not isinstance(indices, list):
                raise TypeError("所选转写片段格式无效。")
            titles = request.get("titles")
            if titles is not None and not isinstance(titles, list):
                raise ValueError("片段标题格式无效。")
            self.server.transcript_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(
                prefix="meeting-audio-clips-", dir=self.server.transcript_path.parent
            ) as directory:
                with self.server.transcript_lock:
                    record = self._load_record()
                    source_path = self._audio_source_path(record)
                    if source_path is None or not source_path.is_file():
                        raise ValueError("没有可用的源录音，请重新导入并转写文件")
                    segments = record["segments"]
                    duration = record["audio_duration"]
                    if legacy_range is not None:
                        quote_start, quote_end = map_segments_to_range(
                            segments,
                            legacy_range[0],
                            legacy_range[1],
                            duration,
                            before,
                            after,
                        )
                        clips = None
                        note = (
                            render_quote_note(
                                record["meeting_name"],
                                segments[legacy_range[0] : legacy_range[1] + 1],
                                quote_start,
                                quote_end,
                            )
                            if format_name == "note"
                            else None
                        )
                    else:
                        quote_start = quote_end = 0.0
                        clips = map_selected_segments(
                            segments, indices, duration, before, after, titles=titles
                        )
                        note = (
                            render_selected_note(record["meeting_name"], clips)
                            if format_name == "note"
                            else None
                        )
                    if format_name == "m4a":
                        snapshot_path = Path(directory) / source_path.name
                        os.link(source_path, snapshot_path)

                if format_name == "note":
                    content = note.encode("utf-8")
                    self.send_response(HTTPStatus.OK)
                    if legacy_range is not None:
                        self.send_header("Content-Type", "text/plain; charset=utf-8")
                        self.send_header(
                            "Content-Disposition", 'attachment; filename="quote-note.txt"'
                        )
                    else:
                        self.send_header("Content-Type", "text/markdown; charset=utf-8")
                        self.send_header(
                            "Content-Disposition", 'attachment; filename="meeting-audio-clips.md"'
                        )
                        self._send_quote_range_headers(clips)
                    self.send_header("Content-Length", str(len(content)))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(content)
                    return

                output_path = Path(directory) / "quote.m4a"
                if legacy_range is not None:
                    render_m4a_quote(snapshot_path, quote_start, quote_end, output_path)
                else:
                    render_selected_audio(snapshot_path, clips, output_path)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "audio/mp4")
                if legacy_range is not None:
                    filename = f"quote-{legacy_range[0] + 1:03d}-{legacy_range[1] + 1:03d}.m4a"
                else:
                    filename = "meeting-audio-clips.m4a"
                    self._send_quote_range_headers(clips)
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Content-Length", str(output_path.stat().st_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                with output_path.open("rb") as audio_file:
                    shutil.copyfileobj(audio_file, self.wfile, length=READ_CHUNK_SIZE)
        except (
            SelectedAudioClipError,
            AudioQuoteError,
            json.JSONDecodeError,
            UnicodeDecodeError,
            ValueError,
            TypeError,
        ) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"音频摘录导出失败：{error}")

    def _audio_quote_range_wav(self) -> None:
        try:
            request = self._read_json_request()
            start_index = request.get("start_index")
            end_index = request.get("end_index")
            if (
                not isinstance(start_index, int)
                or isinstance(start_index, bool)
                or not isinstance(end_index, int)
                or isinstance(end_index, bool)
            ):
                raise TypeError("请选择有效的连续转写范围。")
            before = self._quote_padding(request.get("before_seconds", 0), "起点")
            after = self._quote_padding(request.get("after_seconds", 0), "终点")

            transcript_dir = self.server.transcript_path.parent
            transcript_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(
                prefix="meeting-audio-range-", dir=transcript_dir
            ) as directory:
                output_path = Path(directory) / "range.wav"
                with self.server.transcript_lock:
                    record = self._load_record()
                    source_path = self._audio_source_path(record)
                    if source_path is None:
                        raise ValueError("当前会议没有可用的源音频，无法生成连续 WAV。")
                    if not source_path.is_file():
                        raise ValueError("当前会议的源音频文件不存在，无法生成连续 WAV。")
                    quote_start, quote_end = map_segments_to_range(
                        record["segments"],
                        start_index,
                        end_index,
                        record["audio_duration"],
                        before,
                        after,
                    )
                    snapshot_path = Path(directory) / source_path.name
                    os.link(source_path, snapshot_path)
                    meeting_name = str(record.get("meeting_name") or "未命名会议")

                render_audio_interval_wav(snapshot_path, quote_start, quote_end, output_path)
                meeting_stem = Path(meeting_name.replace("\\", "/")).stem
                meeting_stem = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]+', "-", meeting_stem)
                meeting_stem = meeting_stem.strip(" .-")[:80] or "未命名会议"
                filename = (
                    f"{meeting_stem}-第{start_index + 1:03d}至{end_index + 1:03d}段-"
                    f"{quote_start:.3f}s至{quote_end:.3f}s.wav"
                )
                fallback_filename = f"meeting-range-{start_index + 1:03d}-{end_index + 1:03d}.wav"
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "audio/wav")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{fallback_filename}"; '
                    f"filename*=UTF-8''{quote(filename.encode('utf-8'), safe='')}",
                )
                self.send_header("Content-Length", str(output_path.stat().st_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "private, no-store")
                self.end_headers()
                with output_path.open("rb") as audio_file:
                    shutil.copyfileobj(audio_file, self.wfile, length=READ_CHUNK_SIZE)
        except (
            SelectedAudioClipError,
            AudioQuoteError,
            json.JSONDecodeError,
            UnicodeDecodeError,
            ValueError,
            TypeError,
        ) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"连续 WAV 摘录导出失败：{error}")

    def _audio_quote_range_zip(self) -> None:
        try:
            request = self._read_json_request()
            start_index = request.get("start_index")
            end_index = request.get("end_index")
            if (
                not isinstance(start_index, int)
                or isinstance(start_index, bool)
                or not isinstance(end_index, int)
                or isinstance(end_index, bool)
            ):
                raise TypeError("请选择有效的连续转写范围。")
            before = self._quote_padding(request.get("before_seconds", 0), "起点")
            after = self._quote_padding(request.get("after_seconds", 0), "终点")

            transcript_dir = self.server.transcript_path.parent
            transcript_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(
                prefix="meeting-audio-range-export-", dir=transcript_dir
            ) as directory:
                output_path = Path(directory) / "range.wav"
                archive_path = Path(directory) / "range-export.zip"
                with self.server.transcript_lock:
                    record = self._load_record()
                    source_path = self._audio_source_path(record)
                    if source_path is None:
                        raise ValueError("当前会议没有可用的源音频，无法导出连续摘录。")
                    if not source_path.is_file():
                        raise ValueError("当前会议的源音频文件不存在，无法导出连续摘录。")
                    quote_start, quote_end = map_segments_to_range(
                        record["segments"],
                        start_index,
                        end_index,
                        record["audio_duration"],
                        before,
                        after,
                    )
                    segments = [
                        dict(segment)
                        for segment in record["segments"][start_index : end_index + 1]
                    ]
                    snapshot_path = Path(directory) / source_path.name
                    os.link(source_path, snapshot_path)
                    meeting_name = str(record.get("meeting_name") or "未命名会议")

                render_audio_interval_wav(snapshot_path, quote_start, quote_end, output_path)
                audio_duration = probe_duration(output_path)
                clipped_segments = []
                for segment in segments:
                    start = max(0.0, float(segment["start"]) - quote_start)
                    end = min(audio_duration, float(segment["end"]) - quote_start)
                    if end > start:
                        segment["start"] = start
                        segment["end"] = end
                        clipped_segments.append(segment)
                subtitles = render_subtitles(clipped_segments, "srt")
                with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_STORED) as archive:
                    archive.write(output_path, "audio.wav")
                    archive.writestr("subtitles.srt", subtitles.encode("utf-8"))

                meeting_stem = Path(meeting_name.replace("\\", "/")).stem
                meeting_stem = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]+', "-", meeting_stem)
                meeting_stem = meeting_stem.strip(" .-")[:80] or "未命名会议"
                filename = (
                    f"{meeting_stem}-第{start_index + 1:03d}至{end_index + 1:03d}段-"
                    f"{quote_start:.3f}s至{quote_end:.3f}s.zip"
                )
                fallback_filename = (
                    f"meeting-range-{start_index + 1:03d}-{end_index + 1:03d}.zip"
                )
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{fallback_filename}"; '
                    f"filename*=UTF-8''{quote(filename.encode('utf-8'), safe='')}",
                )
                self.send_header("Content-Length", str(archive_path.stat().st_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "private, no-store")
                self.end_headers()
                with archive_path.open("rb") as archive_file:
                    shutil.copyfileobj(archive_file, self.wfile, length=READ_CHUNK_SIZE)
        except (
            SelectedAudioClipError,
            AudioQuoteError,
            json.JSONDecodeError,
            UnicodeDecodeError,
            ValueError,
            TypeError,
        ) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"连续音频摘录导出失败：{error}")

    def _send_quote_range_headers(self, clips: list[SelectedClip]) -> None:
        boundaries = [
            {
                "index": clip.segment_indices[0],
                "source_start": clip.source_start,
                "source_end": clip.source_end,
                "start": clip.start,
                "end": clip.end,
                "title": clip.title,
            }
            for clip in clips
        ]
        self.send_header(
            "X-Audio-Quote-Ranges",
            json.dumps(boundaries, ensure_ascii=True, separators=(",", ":")),
        )

    @staticmethod
    def _quote_padding(value: object, label: str) -> float:
        number = _finite_number(value)
        if number is None or number < 0 or number > MAX_QUOTE_PADDING_SECONDS:
            raise ValueError(f"{label}留白须为 0 至 {MAX_QUOTE_PADDING_SECONDS:g} 秒")
        return number

    def _audio_source_path(self, record: dict[str, object]) -> Path | None:
        filename = record.get("audio_source")
        duration = record.get("audio_duration")
        if filename is None and duration is None:
            return None
        finite_duration = _finite_number(duration)
        if (
            not isinstance(filename, str)
            or not MEDIA_FILENAME_PATTERN.fullmatch(filename)
            or finite_duration is None
            or finite_duration <= 0
        ):
            raise ValueError("已保存的源音频映射格式无效")
        return self.server.transcript_path.parent / filename

    def _serve_audio(self) -> None:
        try:
            with self.server.transcript_lock:
                source_path = self._audio_source_path(self._load_record())
                if source_path is None:
                    self._send_error(HTTPStatus.NOT_FOUND, "没有可播放的源录音")
                    return
                source = source_path.open("rb")
            with source:
                size = os.fstat(source.fileno()).st_size
                start = 0
                end = size - 1
                status = HTTPStatus.OK
                range_header = self.headers.get("Range")
                if range_header:
                    match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
                    if not match or size == 0 or (not match.group(1) and not match.group(2)):
                        self._send_range_not_satisfiable(size)
                        return
                    if match.group(1):
                        start = int(match.group(1))
                        end = int(match.group(2)) if match.group(2) else size - 1
                    else:
                        suffix_length = int(match.group(2))
                        if suffix_length == 0:
                            self._send_range_not_satisfiable(size)
                            return
                        start = max(0, size - suffix_length)
                        end = size - 1
                    if start >= size or start > end:
                        self._send_range_not_satisfiable(size)
                        return
                    end = min(end, size - 1)
                    status = HTTPStatus.PARTIAL_CONTENT

                content_type = (
                    mimetypes.guess_type(source_path.name)[0] or "application/octet-stream"
                )
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(end - start + 1 if size else 0))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "private, no-store")
                if status == HTTPStatus.PARTIAL_CONTENT:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.end_headers()
                source.seek(start)
                remaining = end - start + 1
                while remaining > 0:
                    chunk = source.read(min(READ_CHUNK_SIZE, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except FileNotFoundError:
            self._send_error(HTTPStatus.NOT_FOUND, "源录音文件不存在")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"读取源录音失败：{error}")

    def _send_range_not_satisfiable(self, size: int) -> None:
        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
        self.send_header("Content-Range", f"bytes */{size}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _persist_media(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=destination.parent, prefix="audio-upload-", delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
                with source.open("rb") as uploaded:
                    shutil.copyfileobj(uploaded, temporary, length=READ_CHUNK_SIZE)
            os.replace(temporary_path, destination)
        except OSError:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise

    def _read_json_request(self) -> dict[str, object]:
        content_length = self._content_length(MAX_JSON_SIZE)
        request = json.loads(self.rfile.read(content_length))
        if not isinstance(request, dict):
            raise TypeError("请求内容必须是 JSON 对象")
        return request

    @staticmethod
    def _validated_segments(value: object) -> list[dict[str, object]]:
        if not isinstance(value, list):
            raise TypeError("转写片段必须是列表")
        segments = []
        for segment in value:
            if not isinstance(segment, dict):
                raise TypeError("转写片段格式无效")
            if not isinstance(segment.get("text"), str):
                raise TypeError("片段正文必须是文字")
            if not isinstance(segment.get("start"), (int, float)) or isinstance(
                segment.get("start"), bool
            ):
                raise TypeError("片段开始时间无效")
            if not isinstance(segment.get("end"), (int, float)) or isinstance(
                segment.get("end"), bool
            ):
                raise TypeError("片段结束时间无效")
            speaker = segment.get("speaker")
            if speaker is not None and not isinstance(speaker, str):
                raise TypeError("发言人格式无效")
            segments.append(dict(segment))
        return segments

    @staticmethod
    def _validate_subtitle_export_segments(
        segments: list[dict[str, object]],
    ) -> None:
        if not segments:
            raise ValueError("没有可导出的字幕片段，请先保存或导入带时间戳的转写片段")
        for segment in segments:
            start = _finite_number(segment.get("start"))
            end = _finite_number(segment.get("end"))
            if start is None or end is None or start < 0 or end <= start:
                raise ValueError(
                    "字幕片段时间戳无效，请检查开始时间和结束时间（结束时间须晚于开始时间）"
                )

    @staticmethod
    def _validated_speakers(value: object) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(name, str) for name in value):
            raise TypeError("发言人姓名必须是列表")
        return [name.strip() for name in value if name.strip()]

    @staticmethod
    def _validated_speaker_renames(value: object) -> dict[str, str]:
        if not isinstance(value, list) or not value:
            raise TypeError("发言人改名必须是非空列表")
        renames: dict[str, str] = {}
        for entry in value:
            if not isinstance(entry, dict):
                raise TypeError("发言人改名格式无效")
            old_name = entry.get("from")
            new_name = entry.get("to")
            if not isinstance(old_name, str) or not isinstance(new_name, str):
                raise TypeError("发言人姓名必须是文字")
            old_name = old_name.strip()
            new_name = new_name.strip()
            if not old_name:
                raise ValueError("原发言人姓名不能为空")
            if old_name in renames:
                raise ValueError(f"重复指定发言人：{old_name}")
            renames[old_name] = new_name
        return renames

    @staticmethod
    def _replacement_terms(request: dict[str, object]) -> tuple[str, str]:
        find_text = request.get("find")
        replacement_text = request.get("replacement")
        if not isinstance(find_text, str):
            raise TypeError("请输入要查找的文字")
        if not find_text:
            raise ValueError("请输入要查找的文字")
        if not isinstance(replacement_text, str):
            raise TypeError("请输入替换文字")
        return find_text, replacement_text

    def _load_record(self) -> dict[str, object]:
        with self.server.transcript_lock:
            try:
                record = json.loads(self.server.transcript_path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return {
                    "segments": [],
                    "chapter_markers": [],
                    "speakers": [],
                    "speaker_colors": {},
                    "undo_segments": None,
                    "undo_patches": None,
                    "audio_source": None,
                    "audio_duration": None,
                    "meeting_name": "未命名会议",
                    "meeting_date": date.today().isoformat(),
                    "minutes_summary": "",
                    "meeting_start_time": "",
                    "meeting_duration_minutes": None,
                    "meeting_timezone": "",
                    "topic_chapters": None,
                    "topic_chapters_generated": False,
                }
            if isinstance(record, list):
                segments = self._validated_segments(record)
                return {
                    "segments": segments,
                    "chapter_markers": [],
                    "speakers": list_speakers(segments),
                    "speaker_colors": {},
                    "undo_segments": None,
                    "undo_patches": None,
                    "audio_source": None,
                    "audio_duration": None,
                    "meeting_name": "未命名会议",
                    "meeting_date": date.today().isoformat(),
                    "minutes_summary": "",
                    "meeting_start_time": "",
                    "meeting_duration_minutes": None,
                    "meeting_timezone": "",
                    "topic_chapters": None,
                    "topic_chapters_generated": False,
                }
            if not isinstance(record, dict):
                raise TypeError("已保存的转写记录格式无效")
            segments = self._validated_segments(record.get("segments", []))
            marker_duration = _finite_number(record.get("audio_duration"))
            if marker_duration is None:
                marker_duration = (
                    max(
                        (_finite_number(segment.get("end")) or 0.0 for segment in segments),
                        default=0.0,
                    )
                    or None
                )
            chapter_markers = record.get("chapter_markers")
            if chapter_markers is None:
                chapter_markers = []
            speakers = self._validated_speakers(record.get("speakers", []))
            undo_segments = record.get("undo_segments")
            validated_undo_segments = (
                self._validated_segments(undo_segments) if undo_segments is not None else None
            )
            return {
                "segments": segments,
                "chapter_markers": validate_markers(chapter_markers, marker_duration),
                "speakers": list_speakers(segments, speakers),
                "speaker_colors": normalize_speaker_colors(
                    record.get("speaker_colors", {}), list_speakers(segments, speakers)
                ),
                "undo_segments": validated_undo_segments,
                "undo_patches": _validated_undo_patches(
                    record.get("undo_patches"), validated_undo_segments
                ),
                "audio_source": record.get("audio_source"),
                "audio_duration": record.get("audio_duration"),
                "meeting_name": record.get("meeting_name", "未命名会议"),
                "meeting_date": self._record_meeting_date(record.get("meeting_date")),
                "minutes_summary": (
                    record.get("minutes_summary", "")
                    if isinstance(record.get("minutes_summary", ""), str)
                    else ""
                ),
                "meeting_start_time": record.get("meeting_start_time", ""),
                "meeting_duration_minutes": record.get("meeting_duration_minutes"),
                "meeting_timezone": record.get("meeting_timezone", ""),
                "topic_chapters": (
                    self._validated_topic_chapters(
                        record["topic_chapters"],
                        {
                            "segments": segments,
                            "audio_duration": record.get("audio_duration"),
                        },
                    )
                    if record.get("topic_chapters") is not None
                    else None
                ),
                "topic_chapters_generated": record.get("topic_chapters_generated") is True,
            }

    @staticmethod
    def _record_meeting_date(value: object) -> str:
        if isinstance(value, str):
            try:
                return date.fromisoformat(value).isoformat()
            except ValueError:
                pass
        return date.today().isoformat()

    def _save_record(self, record: dict[str, object]) -> None:
        with self.server.transcript_lock:
            path = self.server.transcript_path
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, delete=False
            ) as temporary:
                json.dump(record, temporary, ensure_ascii=False, indent=2)
                temporary.write("\n")
                temporary_path = Path(temporary.name)
            os.replace(temporary_path, path)

    def _receive_upload(self, content_length: int, directory: Path) -> tuple[Path, str]:
        content_type = self.headers.get("Content-Type", "")
        header = Message()
        header["Content-Type"] = content_type
        boundary = header.get_boundary()
        if header.get_content_type() != "multipart/form-data" or not boundary:
            raise ValueError("请以 multipart/form-data 上传音频、视频或字幕文件")
        try:
            boundary_bytes = boundary.encode("ascii")
        except UnicodeEncodeError as error:
            raise ValueError("上传边界格式无效") from error
        if len(boundary_bytes) > 200:
            raise ValueError("上传边界格式无效")

        consumed = 0
        first_line = self.rfile.readline(4096)
        consumed += len(first_line)
        if first_line.rstrip(b"\r\n") != b"--" + boundary_bytes:
            raise ValueError("上传内容格式无效")

        header_lines: list[bytes] = []
        header_size = 0
        while True:
            line = self.rfile.readline(4096)
            consumed += len(line)
            header_size += len(line)
            if not line:
                raise ValueError("上传内容不完整")
            if line in {b"\r\n", b"\n"}:
                break
            if header_size > 16 * 1024:
                raise ValueError("上传文件头过长")
            header_lines.append(line)

        if consumed > content_length:
            raise ValueError("上传内容长度与请求头不符")

        part = BytesParser(policy=default).parsebytes(b"".join(header_lines) + b"\r\n")
        uploaded_name = part.get_filename()
        if not uploaded_name:
            raise ValueError("请选择要转写的文件")
        meeting_name = Path(uploaded_name.replace("\\", "/")).name
        extension = Path(meeting_name).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise ValueError("支持 WAV、MP3、M4A、MP4、MOV、MKV、FLAC、OGG、WebM、AAC、SRT 和 VTT 文件")

        upload_path = directory / f"recording{extension}"
        marker = b"\r\n--" + boundary_bytes
        buffer = b""
        bytes_written = 0
        found_end = False
        with upload_path.open("wb") as upload:
            while consumed < content_length:
                chunk = self.rfile.read(min(READ_CHUNK_SIZE, content_length - consumed))
                if not chunk:
                    raise ValueError("上传文件不完整")
                consumed += len(chunk)
                buffer += chunk

                while True:
                    position = buffer.find(marker)
                    if position >= 0 and len(buffer) >= position + len(marker) + 2:
                        suffix = buffer[position + len(marker) : position + len(marker) + 2]
                        if suffix in {b"--", b"\r\n"}:
                            file_chunk = buffer[:position]
                            upload.write(file_chunk)
                            bytes_written += len(file_chunk)
                            found_end = True
                            break
                        upload.write(buffer[: position + 1])
                        bytes_written += position + 1
                        buffer = buffer[position + 1 :]
                        continue

                    if position >= 0:
                        break
                    retained = len(marker) + 2
                    if len(buffer) > retained:
                        safe_length = len(buffer) - retained
                        upload.write(buffer[:safe_length])
                        bytes_written += safe_length
                        buffer = buffer[safe_length:]
                    break
                if found_end:
                    break

            if not found_end:
                raise ValueError("上传文件缺少结束标记")
        if bytes_written == 0:
            raise ValueError("上传文件为空")
        # The request can contain trailing multipart fields. Closing the connection
        # avoids parsing any remaining request bytes as a subsequent HTTP request.
        self.close_connection = True
        return upload_path, meeting_name

    def _content_length(self, maximum: int) -> int:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ValueError("请求缺少 Content-Length")
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ValueError("Content-Length 格式无效") from error
        if length < 0 or length > maximum:
            raise ValueError("上传内容超过大小限制")
        return length

    def _serve_file(self, path: Path) -> None:
        try:
            content = path.read_bytes()
        except OSError:
            self._send_error(HTTPStatus.NOT_FOUND, "未找到该文件")
            return
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {
            "application/javascript",
            "application/json",
        }:
            content_type += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, status: HTTPStatus, payload: object) -> None:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        meeting_cookie = getattr(self, "_meeting_cookie", None)
        if meeting_cookie is not None:
            self.send_header(
                "Set-Cookie",
                f"MTS_MEETING_ID={meeting_cookie}; Path=/; HttpOnly; SameSite=Lax",
            )
        self.end_headers()
        self.wfile.write(content)

    def _send_error(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, {"error": message})


def serve(host: str = "127.0.0.1", port: int = 8000, data_dir: Path | None = None) -> None:
    """Run the local studio web server until interrupted."""
    server = ThreadingHTTPServer((host, port), TranscriptRequestHandler)
    configured_data_dir = data_dir or Path(
        os.environ.get("MTS_DATA_DIR", str(Path.cwd() / ".meeting-transcript-studio"))
    )
    server.transcript_path = configured_data_dir / "transcript.json"
    server.transcript_lock = threading.RLock()
    server.data_dir = configured_data_dir
    server.meeting_locks = {}
    server.meeting_locks_lock = threading.Lock()
    print(f"会议转写工作台已启动：http://{host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n会议转写工作台已关闭")
    finally:
        server.server_close()
