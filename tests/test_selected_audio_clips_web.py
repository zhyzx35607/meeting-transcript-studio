"""真实网页服务上的多段原声导出冒烟测试。"""

from __future__ import annotations

import array
import json
import math
import shutil
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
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
        assert note.index("### 1. 开场发言") < note.index("### 2. 结尾发言")
        assert (
            "### 1. 开场发言\n"
            "- 原始时间范围：00:00:00.000–00:00:02.000\n"
            "- 实际截取边界：00:00:00.000–00:00:02.200\n"
            "- [00:00:00.000–00:00:02.000] 未标注：And so, my fellow Americans,"
        ) in note
        assert (
            "### 2. 结尾发言\n"
            "- 原始时间范围：00:00:09.000–00:00:11.000\n"
            "- 实际截取边界：00:00:08.800–00:00:11.000\n"
            "- [00:00:09.000–00:00:11.000] 未标注：ask what you can do for your country."
        ) in note
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
