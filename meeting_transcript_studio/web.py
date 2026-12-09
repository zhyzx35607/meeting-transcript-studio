"""Small loopback-only web application for local meeting transcription."""

from __future__ import annotations

import json
import mimetypes
import os
import tempfile
import threading
from email.message import Message
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .exporters import render_export
from .speaker_labels import filter_segments, list_speakers, summarize_speakers
from .term_corrections import apply_selected_replacements, preview_replacements
from .transcript_search import search_transcript
from .transcription import transcribe_audio

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"
MAX_UPLOAD_SIZE = 2 * 1024 * 1024 * 1024
MAX_JSON_SIZE = 32 * 1024 * 1024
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
}
READ_CHUNK_SIZE = 64 * 1024


class TranscriptRequestHandler(BaseHTTPRequestHandler):
    """Serve the app and its two JSON endpoints."""

    server_version = "MeetingTranscriptStudio/1.0"

    def do_GET(self) -> None:
        request_url = urlsplit(self.path)
        path = unquote(request_url.path)
        if path in {"/", "/index.html"}:
            self._serve_file(STATIC_DIR / "index.html")
            return
        if path == "/api/transcript":
            record = self._load_record()
            speaker_filters = parse_qs(request_url.query, keep_blank_values=True).get("speaker")
            segments = record["segments"]
            if speaker_filters:
                segments = filter_segments(segments, speaker_filters[0])
            self._send_json(
                HTTPStatus.OK,
                {
                    "segments": segments,
                    "speakers": record["speakers"],
                    "speaker_summary": summarize_speakers(
                        segments,
                        record["speakers"] if not speaker_filters else list_speakers(segments),
                    ),
                    "can_undo": record["undo_segments"] is not None,
                },
            )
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
        path = urlsplit(self.path).path
        if path == "/api/transcribe":
            self._transcribe()
        elif path == "/api/transcript/save":
            self._save_transcript()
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
        else:
            self._send_error(HTTPStatus.NOT_FOUND, "未找到该接口")

    def _transcribe(self) -> None:
        try:
            content_length = self._content_length(MAX_UPLOAD_SIZE)
            with tempfile.TemporaryDirectory(prefix="meeting-upload-") as directory:
                upload_path = self._receive_upload(content_length, Path(directory))
                segments = transcribe_audio(upload_path)
            segments = self._validated_segments(segments)
            with self.server.transcript_lock:
                record = {
                    "segments": segments,
                    "speakers": list_speakers(segments),
                    "undo_segments": None,
                }
                self._save_record(record)
            self._send_json(
                HTTPStatus.OK,
                {"segments": segments, "speakers": record["speakers"]},
            )
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        # Model and decoder exceptions vary across native dependencies.
        except Exception as error:  # noqa: BLE001
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"转写失败：{error}")

    def _save_transcript(self) -> None:
        try:
            request = self._read_json_request()
            segments = self._validated_segments(request.get("segments"))
            speakers = self._validated_speakers(request.get("speakers", []))
            speakers = list_speakers(segments, speakers)
            with self.server.transcript_lock:
                record = self._load_record()
                record["segments"] = segments
                record["speakers"] = speakers
                self._save_record(record)
            self._send_json(
                HTTPStatus.OK,
                {
                    "segments": segments,
                    "speakers": speakers,
                    "speaker_summary": summarize_speakers(segments, speakers),
                },
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"保存请求无效：{error}")
        except OSError as error:
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"保存失败：{error}")

    def _search(self) -> None:
        try:
            request = self._read_json_request()
            query = request.get("query")
            if not isinstance(query, str):
                raise TypeError("请提供搜索关键词")
            result = search_transcript(self._load_record()["segments"], query)
            self._send_json(HTTPStatus.OK, result)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"搜索请求无效：{error}")

    def _replace_preview(self) -> None:
        try:
            request = self._read_json_request()
            find_text, replacement_text = self._replacement_terms(request)
            result = preview_replacements(
                self._load_record()["segments"], find_text, replacement_text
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
                matches = preview_replacements(
                    record["segments"], find_text, replacement_text
                )["matches"]
                valid_ids = {match["id"] for match in matches}
                if any(match_id not in valid_ids for match_id in selected_ids):
                    raise ValueError("所选匹配项已过期，请重新预览")
                updated = apply_selected_replacements(
                    record["segments"], find_text, replacement_text, selected_ids
                )
                if selected_ids:
                    record["undo_segments"] = record["segments"]
                    record["segments"] = updated
                    self._save_record(record)
            self._send_json(
                HTTPStatus.OK,
                {"segments": updated, "replaced": len(selected_ids)},
            )
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as error:
            self._send_error(HTTPStatus.BAD_REQUEST, f"应用修正失败：{error}")

    def _undo(self) -> None:
        with self.server.transcript_lock:
            record = self._load_record()
            previous = record.get("undo_segments")
            if previous is None:
                self._send_json(
                    HTTPStatus.OK,
                    {"segments": record["segments"], "undone": False},
                )
                return
            record["segments"] = previous
            record["undo_segments"] = None
            self._save_record(record)
        self._send_json(
            HTTPStatus.OK,
            {"segments": record["segments"], "undone": True},
        )

    def _export(self) -> None:
        try:
            request = self._read_json_request()
            format_name = request.get("format")
            if format_name == "md":
                format_name = "markdown"
            segments = self._load_record()["segments"]
            if not segments:
                segments = self._validated_segments(request.get("segments", []))
            if format_name not in {"markdown", "txt", "srt", "vtt", "json"}:
                raise ValueError("请提供转写片段和有效的导出格式")
            content = render_export(segments, format_name)
            filename = "transcript.md" if format_name == "markdown" else f"transcript.{format_name}"
            self.send_response(HTTPStatus.OK)
            content_types = {
                "markdown": "text/markdown; charset=utf-8",
                "txt": "text/plain; charset=utf-8",
                "srt": "application/x-subrip; charset=utf-8",
                "vtt": "text/vtt; charset=utf-8",
                "json": "application/json; charset=utf-8",
            }
            self.send_header("Content-Type", content_types[format_name])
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
    def _validated_speakers(value: object) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(name, str) for name in value):
            raise TypeError("发言人姓名必须是列表")
        return [name.strip() for name in value if name.strip()]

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
                return {"segments": [], "speakers": [], "undo_segments": None}
            if isinstance(record, list):
                segments = self._validated_segments(record)
                return {
                    "segments": segments,
                    "speakers": list_speakers(segments),
                    "undo_segments": None,
                }
            if not isinstance(record, dict):
                raise TypeError("已保存的转写记录格式无效")
            segments = self._validated_segments(record.get("segments", []))
            speakers = self._validated_speakers(record.get("speakers", []))
            undo_segments = record.get("undo_segments")
            return {
                "segments": segments,
                "speakers": list_speakers(segments, speakers),
                "undo_segments": (
                    self._validated_segments(undo_segments) if undo_segments is not None else None
                ),
            }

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

    def _receive_upload(self, content_length: int, directory: Path) -> Path:
        content_type = self.headers.get("Content-Type", "")
        header = Message()
        header["Content-Type"] = content_type
        boundary = header.get_boundary()
        if header.get_content_type() != "multipart/form-data" or not boundary:
            raise ValueError("请以 multipart/form-data 上传音频或视频文件")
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
        filename = part.get_filename()
        if not filename:
            raise ValueError("请选择要转写的文件")
        extension = Path(filename.replace("\\", "/")).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise ValueError("支持 WAV、MP3、M4A、MP4、MOV、MKV、FLAC、OGG、WebM 和 AAC 文件")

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
        return upload_path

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
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, status: HTTPStatus, payload: object) -> None:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def _send_error(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, {"error": message})


def serve(
    host: str = "127.0.0.1", port: int = 8000, data_dir: Path | None = None
) -> None:
    """Run the local studio web server until interrupted."""
    server = ThreadingHTTPServer((host, port), TranscriptRequestHandler)
    configured_data_dir = data_dir or Path(
        os.environ.get("MTS_DATA_DIR", str(Path.cwd() / ".meeting-transcript-studio"))
    )
    server.transcript_path = configured_data_dir / "transcript.json"
    server.transcript_lock = threading.RLock()
    print(f"会议转写工作台已启动：http://{host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n会议转写工作台已关闭")
    finally:
        server.server_close()
