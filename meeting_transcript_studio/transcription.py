"""Local speech recognition backed by faster-whisper."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from tempfile import gettempdir
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from faster_whisper import WhisperModel


class ModelPreparationError(RuntimeError):
    def __init__(self, message: str, model_path: str) -> None:
        super().__init__(message)
        self.model_path = model_path


_stage_reporter: ContextVar[Callable[[str, str], None] | None] = ContextVar(
    "transcription_stage_reporter", default=None
)


@contextmanager
def transcription_stage_reporter(
    reporter: Callable[[str, str], None],
) -> Iterator[None]:
    token = _stage_reporter.set(reporter)
    try:
        yield
    finally:
        _stage_reporter.reset(token)


def report_transcription_stage(stage: str, model_path: str) -> None:
    reporter = _stage_reporter.get()
    if reporter is not None:
        reporter(stage, model_path)


def model_configuration() -> tuple[str, str]:
    model_size = os.environ.get("MTS_MODEL", "tiny")
    configured_path = Path(model_size).expanduser()
    if configured_path.is_absolute() or configured_path.exists():
        resolved_path = str(configured_path.resolve())
        return resolved_path, resolved_path
    cache_root = Path(
        os.environ.get(
            "MTS_MODEL_CACHE",
            str(Path(gettempdir()) / "meeting-transcript-studio" / "models"),
        )
    ).expanduser()
    return model_size, str(cache_root.resolve())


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
    try:
        import av
        from faster_whisper import WhisperModel
        from faster_whisper import audio as faster_whisper_audio
    except ImportError as error:
        raise ModelPreparationError(
            f"无法加载本地转写依赖。模型路径：{download_root}。"
            "请重新安装项目依赖后重试。",
            download_root,
        ) from error

    faster_whisper_audio.av = _compatible_av_module(av)

    try:
        return WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8",
            download_root=download_root,
        )
    except Exception as error:
        raise ModelPreparationError(
            f"本地语音模型“{model_size}”准备失败。模型路径：{download_root}。"
            f"首次使用需要联网下载，请检查网络和目录写入权限后重试；"
            f"若使用本地模型，请确认路径有效。原因：{error}",
            download_root,
        ) from error


def transcribe_audio(audio_path: Path) -> list[dict[str, float | str | None]]:
    """Transcribe an audio or video file locally and return timestamped segments."""
    model_size, model_path = model_configuration()
    cache_root = model_path
    language = os.environ.get("MTS_LANGUAGE") or None
    report_transcription_stage("preparing_model", model_path)
    model = _model(model_size, cache_root)
    report_transcription_stage("processing_audio", model_path)
    segments, _ = model.transcribe(
        str(audio_path),
        language=language,
        beam_size=5,
        vad_filter=True,
    )
    report_transcription_stage("transcribing", model_path)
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
