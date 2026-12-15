import json
import re
import wave
from pathlib import Path
from types import SimpleNamespace

from meeting_transcript_studio import transcription
from meeting_transcript_studio.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"


def test_pyav_19_compatibility_removes_unsupported_metadata_errors_keyword() -> None:
    calls: dict[str, object] = {}

    class PyAV:
        __version__ = "19.0.2"

        @staticmethod
        def open(*args: object, **options: object) -> str:
            calls["args"] = args
            calls["options"] = options
            return "container"

    compatible_av = transcription._compatible_av_module(PyAV)

    assert compatible_av.open("recording.wav", mode="r", metadata_errors="ignore") == "container"
    assert calls == {"args": ("recording.wav",), "options": {"mode": "r"}}


def test_cli_exports_transcription_without_downloading_a_model(
    tmp_path: Path, monkeypatch
) -> None:
    output_dir = tmp_path / "transcript"
    model_cache = tmp_path / "models"
    calls: dict[str, object] = {}

    with wave.open(str(FIXTURE), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()

    class Model:
        def transcribe(self, audio_path: str, **options: object):
            calls["audio_path"] = audio_path
            calls["options"] = options
            return iter(
                [
                    SimpleNamespace(start=0.5, end=1.0, text=" Hello"),
                    SimpleNamespace(start=1.0, end=2.0, text="world "),
                ]
            ), None

    def load_model(model_size: str, download_root: str) -> Model:
        calls["model_size"] = model_size
        calls["download_root"] = download_root
        return Model()

    monkeypatch.setattr(transcription, "_model", load_model)
    monkeypatch.setenv("MTS_MODEL", "tiny.en")
    monkeypatch.setenv("MTS_MODEL_CACHE", str(model_cache))
    monkeypatch.setenv("MTS_LANGUAGE", "en")

    assert main(["--input", str(FIXTURE), "--output", str(output_dir)]) == 0
    assert calls == {
        "model_size": "tiny.en",
        "download_root": str(model_cache),
        "audio_path": str(FIXTURE),
        "options": {"language": "en", "beam_size": 5, "vad_filter": True},
    }

    assert {
        "transcript.md",
        "transcript.html",
        "transcript.txt",
        "transcript.srt",
        "transcript.vtt",
        "transcript.json",
    }.issubset({path.name for path in output_dir.iterdir()})

    markdown = (output_dir / "transcript.md").read_text(encoding="utf-8")
    html = (output_dir / "transcript.html").read_text(encoding="utf-8")
    subtitles = (output_dir / "transcript.srt").read_text(encoding="utf-8")
    segments = json.loads((output_dir / "transcript.json").read_text(encoding="utf-8"))

    assert markdown.strip()
    assert html.startswith("<!doctype html>")
    assert "Hello" in html and "world" in html
    assert re.search(
        r"\*\*\d{2}:\d{2}:\d{2}:\d{3}–\d{2}:\d{2}:\d{2}:\d{3}\*\*",
        markdown,
    )
    assert subtitles.startswith("1\n")
    assert " --> " in subtitles
    assert [segment["text"] for segment in segments] == ["Hello", "world"]
    assert all(0 <= segment["start"] <= segment["end"] <= duration + 1 for segment in segments)
    assert [segment["start"] for segment in segments] == sorted(
        segment["start"] for segment in segments
    )
