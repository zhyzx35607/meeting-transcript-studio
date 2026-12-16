"""按转写片段顺序剪辑并拼接会议原声。"""

from __future__ import annotations

import math
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

MAX_PADDING_SECONDS = 5.0


class SelectedAudioClipError(ValueError):
    """选段无法映射或导出时抛出。"""


@dataclass(frozen=True)
class SelectedClip:
    """一个选段及其原始转写边界和实际截取边界。"""

    segment_indices: tuple[int, ...]
    source_start: float
    source_end: float
    start: float
    end: float
    segments: tuple[Mapping[str, object], ...]
    title: str = ""


def map_selected_segments(
    segments: Sequence[Mapping[str, object]],
    selected_indices: Sequence[int],
    duration: float,
    before_seconds: float = 0,
    after_seconds: float = 0,
    titles: Sequence[str] | None = None,
) -> list[SelectedClip]:
    """将转写片段索引按用户顺序映射为可拼接的音频区间。

    每个索引对应一个选段；相邻选段仍保留为独立片段，导出时按传入顺序
    拼接。重复索引会报错，避免无意重复一段原声。
    """
    if not selected_indices:
        raise SelectedAudioClipError("请至少选择一段转写内容。")
    duration = _finite_number(duration, "源音频时长")
    if duration <= 0:
        raise SelectedAudioClipError("源音频时长无效，无法导出音频摘录。")
    before = _padding(before_seconds, "起点")
    after = _padding(after_seconds, "终点")
    if titles is not None and len(titles) != len(selected_indices):
        raise SelectedAudioClipError("片段标题数量与所选片段不一致。")

    result: list[SelectedClip] = []
    seen: set[int] = set()
    for position, index in enumerate(selected_indices):
        if (
            not isinstance(index, int)
            or isinstance(index, bool)
            or index < 0
            or index >= len(segments)
        ):
            raise SelectedAudioClipError("所选转写片段无效，请重新选择。")
        if index in seen:
            raise SelectedAudioClipError("同一段转写内容不能重复选择。")
        seen.add(index)
        segment = segments[index]
        source_start = _finite_number(segment.get("start"), "片段开始时间")
        source_end = _finite_number(segment.get("end"), "片段结束时间")
        if source_start < 0 or source_end <= source_start:
            raise SelectedAudioClipError("所选片段的时间范围无效。")
        clipped_start = max(0.0, source_start - before)
        clipped_end = min(duration, source_end + after)
        if clipped_start >= duration or clipped_end <= clipped_start:
            raise SelectedAudioClipError("所选片段超出源音频范围。")
        title = str(titles[position]).strip() if titles is not None else ""
        result.append(
            SelectedClip(
                segment_indices=(index,),
                source_start=source_start,
                source_end=source_end,
                start=clipped_start,
                end=clipped_end,
                segments=(segment,),
                title=title,
            )
        )
    return result


def render_selected_audio(
    source_path: Path,
    clips: Sequence[SelectedClip],
    output_path: Path,
) -> None:
    """使用 FFmpeg 按 clips 顺序拼接真实原声并编码为 AAC/M4A。"""
    if not clips:
        raise SelectedAudioClipError("没有可导出的音频片段。")
    if not source_path.is_file():
        raise SelectedAudioClipError("找不到会议原始录音。")

    filters: list[str] = []
    for index, clip in enumerate(clips):
        start = _finite_number(clip.start, "摘录开始时间")
        end = _finite_number(clip.end, "摘录结束时间")
        if start < 0 or end <= start:
            raise SelectedAudioClipError("摘录时间范围无效。")
        filters.append(
            f"[0:a:0]atrim=start={start:.6f}:end={end:.6f},"
            f"asetpts=PTS-STARTPTS[a{index}]"
        )
    inputs = "".join(f"[a{index}]" for index in range(len(clips)))
    filters.append(f"{inputs}concat=n={len(clips)}:v=0:a=1[outa]")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source_path),
                "-filter_complex",
                ";".join(filters),
                "-map",
                "[outa]",
                "-vn",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(output_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise SelectedAudioClipError(
            "无法拼接音频摘录，请确认录音包含可用音轨并已安装 FFmpeg。"
        ) from error
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise SelectedAudioClipError("FFmpeg 未生成有效的 M4A 音频摘录。")


def render_selected_note(meeting_name: str, clips: Sequence[SelectedClip]) -> str:
    """生成带会议名、原始时间范围、实际边界和逐段文字的 Markdown 摘录。"""
    if not clips:
        raise SelectedAudioClipError("没有选中的转写片段，无法生成文字摘录。")
    name = Path(str(meeting_name).replace("\\", "/")).name or "未命名会议"
    lines = ["# 会议音频摘录", "", f"- 原会议：{name}", "", "## 选段内容", ""]
    ordered_clips = sorted(
        clips,
        key=lambda clip: (
            _finite_number(clip.source_start, "片段开始时间"),
            _finite_number(clip.source_end, "片段结束时间"),
        ),
    )
    for position, clip in enumerate(ordered_clips, start=1):
        title = clip.title or f"片段 {position}"
        lines.extend(
            [
                f"### {position}. {title}",
                f"- 原始时间范围：{_format_time(clip.source_start)}–{_format_time(clip.source_end)}",
                f"- 实际截取边界：{_format_time(clip.start)}–{_format_time(clip.end)}",
            ]
        )
        for segment in clip.segments:
            start = _finite_number(segment.get("start"), "片段开始时间")
            end = _finite_number(segment.get("end"), "片段结束时间")
            speaker = str(segment.get("speaker") or "未标注").strip() or "未标注"
            text = str(segment.get("text") or "").strip()
            lines.append(f"- [{_format_time(start)}–{_format_time(end)}] {speaker}：{text}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_selected_transcript_note(
    meeting_name: str,
    segments: Sequence[Mapping[str, object]],
    selected_indices: Sequence[int],
    titles: Sequence[str] | None = None,
) -> str:
    """Render a selected-segment Markdown note without requiring source audio."""
    if not selected_indices:
        raise SelectedAudioClipError("请至少选择一段转写内容。")
    if titles is not None and len(titles) != len(selected_indices):
        raise SelectedAudioClipError("片段标题数量与所选片段不一致。")

    name = Path(str(meeting_name).replace("\\", "/")).name or "未命名会议"
    lines = ["# 会议音频摘录", "", f"- 原会议：{name}", "", "## 选段内容", ""]
    seen: set[int] = set()
    selected: list[tuple[int, int, str, Mapping[str, object]]] = []
    for position, index in enumerate(selected_indices):
        if (
            not isinstance(index, int)
            or isinstance(index, bool)
            or index < 0
            or index >= len(segments)
        ):
            raise SelectedAudioClipError("所选转写片段无效，请重新选择。")
        if index in seen:
            raise SelectedAudioClipError("同一段转写内容不能重复选择。")
        seen.add(index)

        segment = segments[index]
        title = str(titles[position]).strip() if titles is not None else ""
        selected.append((position, index, title, segment))

    selected.sort(key=lambda item: _transcript_segment_time_key(item[3], item[0]))
    for output_position, (_selection_position, _index, title, segment) in enumerate(
        selected, start=1
    ):
        lines.append(f"### {output_position}. {title or f'片段 {output_position}'}")
        start = segment.get("start")
        end = segment.get("end")
        if (
            isinstance(start, (int, float))
            and not isinstance(start, bool)
            and isinstance(end, (int, float))
            and not isinstance(end, bool)
            and math.isfinite(start)
            and math.isfinite(end)
            and start >= 0
            and end > start
        ):
            lines.append(f"- 时间范围：{_format_time(start)}–{_format_time(end)}")
        speaker = str(segment.get("speaker") or "未标注").strip() or "未标注"
        text = str(segment.get("text") or "").strip()
        lines.append(f"- {speaker}：{text}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _finite_number(value: object, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise SelectedAudioClipError(f"{label}无效。")
    try:
        number = float(value)
    except OverflowError as error:
        raise SelectedAudioClipError(f"{label}无效。") from error
    if not math.isfinite(number):
        raise SelectedAudioClipError(f"{label}无效。")
    return number


def _padding(value: object, label: str) -> float:
    seconds = _finite_number(value, f"{label}留白")
    if seconds < 0 or seconds > MAX_PADDING_SECONDS:
        raise SelectedAudioClipError(f"{label}留白须为 0 至 {MAX_PADDING_SECONDS:g} 秒。")
    return seconds


def _transcript_segment_time_key(
    segment: Mapping[str, object], selection_position: int
) -> tuple[int, float, int]:
    start = segment.get("start")
    if (
        isinstance(start, (int, float))
        and not isinstance(start, bool)
    ):
        try:
            timestamp = float(start)
        except OverflowError:
            timestamp = math.inf
        if math.isfinite(timestamp) and timestamp >= 0:
            return 0, timestamp, selection_position
    return 1, 0.0, selection_position


def _format_time(seconds: float) -> str:
    milliseconds = round(_finite_number(seconds, "时间") * 1000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02}.{milliseconds:03}"
