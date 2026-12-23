"""真实网页服务上的多段原声导出冒烟测试。"""

from __future__ import annotations

import array
import io
import json
import math
import shutil
import threading
import wave
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.request import Request, urlopen

import pytest

from meeting_transcript_studio import web
from meeting_transcript_studio.audio_quotes import probe_duration

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"
SAMPLE_RATE = 16_000


def _decode_mono(path: Path) -> array.array[int]:
    import subprocess

    decoded = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-",
        ]
    )
    samples = array.array("h")
    samples.frombytes(decoded)
    return samples


def _correlation(left: array.array[int], right: array.array[int]) -> float:
    count = min(len(left), len(right))
    left = left[:count]
    right = right[:count]
    left_mean = sum(left) / count
    right_mean = sum(right) / count
    covariance = sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right))
    left_variance = sum((value - left_mean) ** 2 for value in left)
    right_variance = sum((value - right_mean) ** 2 for value in right)
    return covariance / math.sqrt(left_variance * right_variance)


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="多段原声导出需要 FFmpeg 和 ffprobe",
)
def test_running_web_app_exports_two_selected_real_audio_clips(tmp_path: Path, monkeypatch) -> None:
    # 固定真实录音对应的文字和时间，避免测试依赖首次下载语音识别模型。
    segments = [
        {"start": 0.0, "end": 2.0, "text": "And so, my fellow Americans,", "speaker": None},
        {"start": 3.0, "end": 5.0, "text": "ask not what your country can do for you", "speaker": None},
        {"start": 9.0, "end": 11.0, "text": "ask what you can do for your country.", "speaker": None},
    ]
    monkeypatch.setattr(web, "transcribe_audio", lambda _path: segments)
    transcript_path = tmp_path / "data" / "transcript.json"
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base_url) as response:
            page = response.read().decode("utf-8")
        assert 'id="audio-quote-panel"' in page
        assert "剪出这段原声" in page

        boundary = "selected-audio-clips-smoke"
        body = (
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="肯尼迪演说.wav"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode()
            + FIXTURE.read_bytes()
            + f"\r\n--{boundary}--\r\n".encode()
        )
        upload = Request(
            f"{base_url}/api/transcribe",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urlopen(upload) as response:
            assert json.loads(response.read())["audio_available"] is True

        payload = {
            "selected_indices": [2, 0],
            "titles": ["结尾发言", "开场发言"],
            "before_seconds": 0.2,
            "after_seconds": 0.2,
        }

        def request_export(format_name: str) -> tuple[bytes, dict[str, object]]:
            request_payload = {**payload, "format": format_name}
            request = Request(
                f"{base_url}/api/audio-quote",
                data=json.dumps(request_payload).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request) as response:
                ranges = json.loads(response.headers["X-Audio-Quote-Ranges"])
                return response.read(), ranges

        audio_bytes, ranges = request_export("m4a")
        assert [item["index"] for item in ranges] == [2, 0]
        assert [(item["start"], item["end"]) for item in ranges] == [
            (8.8, 11.0),
            (0.0, 2.2),
        ]
        audio_path = tmp_path / "原声摘录.m4a"
        audio_path.write_bytes(audio_bytes)
        assert probe_duration(audio_path) == pytest.approx(4.4, abs=0.15)

        output = _decode_mono(audio_path)
        source = _decode_mono(FIXTURE)
        window = int(0.5 * SAMPLE_RATE)
        first = output[int(0.2 * SAMPLE_RATE) : int(0.2 * SAMPLE_RATE) + window]
        second_start = int(2.2 * SAMPLE_RATE + 0.2 * SAMPLE_RATE)
        second = output[second_start : second_start + window]
        expected_end = source[int(9.0 * SAMPLE_RATE) :][:window]
        expected_start = source[int(0.2 * SAMPLE_RATE) :][:window]
        assert _correlation(first, expected_end) > 0.8
        assert _correlation(second, expected_start) > 0.8
        assert _correlation(first, expected_end) > _correlation(first, expected_start) + 0.3

        note_bytes, _ = request_export("note")
        note = note_bytes.decode("utf-8")
        assert "原会议：肯尼迪演说.wav" in note
        assert note.index("结尾发言") < note.index("开场发言")
        assert "原始时间范围：00:00:09.000–00:00:11.000" in note
        assert "实际截取边界：00:00:08.800–00:00:11.000" in note
        assert "ask what you can do for your country." in note
        assert "原始时间范围：00:00:00.000–00:00:02.000" in note
        assert "And so, my fellow Americans," in note

        range_request = Request(
            f"{base_url}/api/audio-quote/range-wav",
            data=json.dumps({"start_index": 1, "end_index": 2}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(range_request) as response:
            assert response.headers["Content-Type"] == "audio/wav"
            disposition = response.headers["Content-Disposition"]
            filename = unquote(disposition.partition("filename*=UTF-8''")[2])
            range_audio = response.read()
        assert filename == "肯尼迪演说-第002至003段-3.000s至11.000s.wav"
        range_path = tmp_path / filename
        range_path.write_bytes(range_audio)
        assert probe_duration(range_path) == pytest.approx(8.0, abs=0.03)
        range_output = _decode_mono(range_path)
        first = range_output[int(0.3 * SAMPLE_RATE) : int(0.8 * SAMPLE_RATE)]
        last_start = int(7.3 * SAMPLE_RATE)
        last = range_output[last_start : last_start + int(0.5 * SAMPLE_RATE)]
        expected_first = source[int(3.3 * SAMPLE_RATE) : int(3.8 * SAMPLE_RATE)]
        expected_last = source[int(10.3 * SAMPLE_RATE) : int(10.8 * SAMPLE_RATE)]
        assert _correlation(first, expected_first) > 0.99
        assert _correlation(last, expected_last) > 0.99
        assert len(range_output) < len(source)
        source_path = transcript_path.parent / json.loads(
            transcript_path.read_text(encoding="utf-8")
        )["audio_source"]
        assert source_path.read_bytes() == FIXTURE.read_bytes()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_contiguous_wav_endpoint_explains_missing_meeting_audio_in_chinese(
    tmp_path: Path,
) -> None:
    transcript_path = tmp_path / "data" / "transcript.json"
    transcript_path.parent.mkdir(parents=True)
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "只有字幕的会议",
                "segments": [{"start": 0.0, "end": 1.0, "text": "待核听", "speaker": None}],
                "audio_source": None,
                "audio_duration": None,
            }
        ),
        encoding="utf-8",
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.transcript_path = transcript_path
    server.transcript_lock = threading.RLock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for endpoint in ("range-wav", "range-zip"):
            request = Request(
                f"http://127.0.0.1:{server.server_port}/api/audio-quote/{endpoint}",
                data=json.dumps({"start_index": 0, "end_index": 0}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with pytest.raises(HTTPError) as error:
                urlopen(request)
            assert error.value.code == 400
            message = error.value.read().decode("utf-8")
            assert "当前会议没有可用的源音频" in message
            assert "Content-Disposition" not in error.value.headers
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="音频摘录导出需要 FFmpeg 和 ffprobe",
)
def test_range_zip_exports_bound_meeting_audio_and_saved_subtitles(tmp_path: Path) -> None:
    meeting_id = "b" * 32
    other_meeting_id = "a" * 32
    data_dir = tmp_path / "data"
    root_transcript_path = data_dir / "transcript.json"
    root_transcript_path.parent.mkdir(parents=True)
    root_transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "未选择会议",
                "segments": [],
                "audio_source": None,
                "audio_duration": None,
            }
        ),
        encoding="utf-8",
    )

    other_dir = data_dir / "meetings" / other_meeting_id
    other_dir.mkdir(parents=True)
    other_audio_name = f"audio-{other_meeting_id}.wav"
    shutil.copyfile(FIXTURE, other_dir / other_audio_name)
    (other_dir / "transcript.json").write_text(
        json.dumps(
            {
                "meeting_name": "另一场会议",
                "segments": [{"start": 1.0, "end": 2.0, "text": "其他会议的内容"}],
                "audio_source": other_audio_name,
                "audio_duration": probe_duration(other_dir / other_audio_name),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    meeting_dir = data_dir / "meetings" / meeting_id
    meeting_dir.mkdir(parents=True)
    audio_name = f"audio-{meeting_id}.wav"
    audio_path = meeting_dir / audio_name
    shutil.copyfile(Path(__file__).parent / "fixtures" / "search-and-correction.wav", audio_path)
    transcript_path = meeting_dir / "transcript.json"
    transcript_path.write_text(
        json.dumps(
            {
                "meeting_name": "已保存校正稿",
                "segments": [
                    {"start": 0.5, "end": 1.0, "text": "上一段"},
                    {
                        "start": 1.6,
                        "end": 2.8,
                        "speaker": "周宁",
                        "text": "校正后的保存文本。",
                    },
                ],
                "audio_source": audio_name,
                "audio_duration": 2.2,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    saved_transcript = transcript_path.read_bytes()
    saved_audio = audio_path.read_bytes()

    server = ThreadingHTTPServer(("127.0.0.1", 0), web.TranscriptRequestHandler)
    server.data_dir = data_dir
    server.transcript_path = root_transcript_path
    server.transcript_lock = threading.RLock()
    server.meeting_locks = {}
    server.meeting_locks_lock = threading.Lock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    request = Request(
        f"http://127.0.0.1:{server.server_port}/api/audio-quote/range-zip?meeting={meeting_id}",
        data=json.dumps(
            {
                "start_index": 1,
                "end_index": 1,
                "before_seconds": 0.2,
                "after_seconds": 0.4,
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request) as response:
            assert response.headers["Content-Type"] == "application/zip"
            assert response.headers["Cache-Control"] == "private, no-store"
            archive_bytes = response.read()

        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            assert archive.namelist() == ["audio.wav", "subtitles.srt"]
            assert archive.testzip() is None
            subtitles = archive.read("subtitles.srt").decode("utf-8")
            with wave.open(io.BytesIO(archive.read("audio.wav"))) as audio_file:
                duration = audio_file.getnframes() / audio_file.getframerate()

        assert duration == pytest.approx(0.8, abs=0.03)
        assert subtitles == (
            "1\n"
            "00:00:00,200 --> 00:00:00,800\n"
            "周宁：校正后的保存文本。\n"
        )
        assert transcript_path.read_bytes() == saved_transcript
        assert audio_path.read_bytes() == saved_audio
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
