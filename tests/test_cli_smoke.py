import json
import re
import wave
from pathlib import Path

from meeting_transcript_studio.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"


def test_cli_transcribes_real_audio_and_writes_exports(tmp_path: Path) -> None:
    output_dir = tmp_path / "transcript"

    # This is an 11-second public-domain speech recording, not generated test audio.
    with wave.open(str(FIXTURE), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()

    assert main(["--input", str(FIXTURE), "--output", str(output_dir)]) == 0

    assert {
        "transcript.md",
        "transcript.txt",
        "transcript.srt",
        "transcript.vtt",
        "transcript.json",
    }.issubset({path.name for path in output_dir.iterdir()})

    markdown = (output_dir / "transcript.md").read_text(encoding="utf-8")
    subtitles = (output_dir / "transcript.srt").read_text(encoding="utf-8")
    segments = json.loads((output_dir / "transcript.json").read_text(encoding="utf-8"))

    assert markdown.strip()
    assert re.search(r"\*\*\d{2}:\d{2}:\d{2}:\d{3}\*\*", markdown)
    assert subtitles.startswith("1\n")
    assert " --> " in subtitles
    assert segments and all(segment["text"].strip() for segment in segments)
    assert all(0 <= segment["start"] <= segment["end"] <= duration + 1 for segment in segments)
    assert [segment["start"] for segment in segments] == sorted(
        segment["start"] for segment in segments
    )
