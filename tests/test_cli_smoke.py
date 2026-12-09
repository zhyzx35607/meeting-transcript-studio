import json
from pathlib import Path

from meeting_transcript_studio.cli import main


FIXTURE = Path(__file__).parent / "fixtures" / "short.wav"


def test_cli_transcribes_real_audio_and_writes_exports(tmp_path: Path) -> None:
    output_dir = tmp_path / "transcript"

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
    assert subtitles.strip()
    assert segments
    assert any(segment["text"].strip() for segment in segments)
    assert all(segment["end"] >= segment["start"] for segment in segments)
