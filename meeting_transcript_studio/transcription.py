"""Local speech recognition backed by faster-whisper."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from tempfile import gettempdir
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from faster_whisper import WhisperModel


class _PyAV19Compatibility:
    def __init__(self, av_module: Any) -> None:
        self._av_module = av_module

    def __getattr__(self, name: str) -> Any:
        return getattr(self._av_module, name)

    def open(self, *args: Any, **kwargs: Any) -> Any:
        kwargs.pop("metadata_errors", None)
        return self._av_module.open(*args, **kwargs)


def _compatible_av_module(av_module: Any) -> Any:
    major_version = int(av_module.__version__.split(".", maxsplit=1)[0])
    if major_version >= 19:
        return _PyAV19Compatibility(av_module)
    return av_module


@lru_cache(maxsize=2)
def _model(model_size: str, download_root: str) -> WhisperModel:
    # Import the native speech stack only when a recording is actually opened.
    # This keeps `--help` and the local web server startup lightweight.
    import av
    from faster_whisper import WhisperModel
    from faster_whisper import audio as faster_whisper_audio

    faster_whisper_audio.av = _compatible_av_module(av)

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
