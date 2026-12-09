"""Small loopback-only web application for local meeting transcription."""

from __future__ import annotations

import json
import mimetypes
import tempfile
from email.message import Message
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .exporters import render_export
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
        path = unquote(urlsplit(self.path).path)
        if path in {"/", "/index.html"}:
            self._serve_file(STATIC_DIR / "index.html")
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
            self._send_json(HTTPStatus.OK, {"segments": segments})
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
        # Model and decoder exceptions vary across native dependencies.
        except Exception as error:  # noqa: BLE001
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"转写失败：{error}")

    def _export(self) -> None:
        try:
            content_length = self._content_length(MAX_JSON_SIZE)
            request = json.loads(self.rfile.read(content_length))
            if not isinstance(request, dict):
                raise TypeError("请求内容必须是 JSON 对象")
            segments = request.get("segments")
            format_name = request.get("format")
            if format_name == "md":
                format_name = "markdown"
            if not isinstance(segments, list) or format_name not in {"markdown", "txt", "srt", "vtt", "json"}:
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


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run the local studio web server until interrupted."""
    server = ThreadingHTTPServer((host, port), TranscriptRequestHandler)
    print(f"会议转写工作台已启动：http://{host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n会议转写工作台已关闭")
    finally:
        server.server_close()
