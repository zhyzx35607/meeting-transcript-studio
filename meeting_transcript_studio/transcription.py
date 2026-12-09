"""Local speech recognition backed by faster-whisper."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from tempfile import gettempdir
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from faster_whisper import WhisperModel


@lru_cache(maxsize=2)
def _model(model_size: str, download_root: str) -> WhisperModel:
    # Import the native speech stack only when a recording is actually opened.
    # This keeps `--help` and the local web server startup lightweight.
    from faster_whisper import WhisperModel

    return WhisperModel(
        model_size,
        device="cpu",
        compute_type="int8",
        download_root=download_root,
    )


def transcribe_audio(audio_path: Path) -> list[dict[str, float | str | None]]:
    """Transcribe an audio or video file locally and return timestamped segments."""
    model_size = os.environ.get("MTS_MODEL", "tiny")
    cache_root = Path(
        os.environ.get(
            "MTS_MODEL_CACHE",
            str(Path(gettempdir()) / "meeting-transcript-studio" / "models"),
        )
    )
    language = os.environ.get("MTS_LANGUAGE") or None
    segments, _ = _model(model_size, str(cache_root)).transcribe(
        str(audio_path),
        language=language,
        beam_size=5,
        vad_filter=True,
    )
    return [
        {
            "start": float(segment.start),
            "end": float(segment.end),
            "text": segment.text.strip(),
            "speaker": None,
        }
        for segment in segments
        if segment.text.strip()
    ]
