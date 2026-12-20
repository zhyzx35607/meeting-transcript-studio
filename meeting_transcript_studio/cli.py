"""会议转写工作台命令行入口。"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from .exporters import render_export


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meeting-transcript-studio",
        description="在本机转写、校对并导出会议录音。",
        epilog=(
            "示例：\n"
            "  meeting-transcript-studio\n"
            "  meeting-transcript-studio --port 8080\n"
            "  meeting-transcript-studio --input 会议录音.wav --output ./会议记录\n"
            "  meeting-transcript-studio --transcript transcript.json --search 预算\n"
            "  meeting-transcript-studio --transcript transcript.json --speaker 张敏 --select 1,3 --format csv --export 发言片段.csv\n\n"
            "不带 --input 和 --output 时启动浏览器工作台，可搜索原话、定位回听并整理转写。\n"
            "使用 --transcript 可在已保存的 JSON 转写中按关键词和/或发言人筛选；命中编号从 1 开始。\n"
            "打开会议后，可在“会议纪要”查看摘要，在“会议记录”查看逐段转写；“发言统计与标注”可查看发言时长、轮次和占比，并点击统计项定位到对应片段。\n"
            "在转写编辑器的“批量修正术语”中输入错词和正确写法，预览命中、排除个别片段后应用；需要时可撤销上次批量修正。"
        ),
        add_help=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser._optionals.title = "选项"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("--input", type=Path, help="待转写的音频或视频文件")
    parser.add_argument("--output", type=Path, help="命令行转写结果的输出目录")
    parser.add_argument("--transcript", type=Path, help="已保存的转写 JSON 文件")
    parser.add_argument("--search", help="筛选包含该关键词的转写片段")
    parser.add_argument("--speaker", help="只显示该发言人的片段；用“未标注”筛选无标签片段，可单独使用")
    parser.add_argument(
        "--select", type=_parse_selection, metavar="编号,...", help="选择命中编号，例如 1,3"
    )
    parser.add_argument(
        "--format", choices=("markdown", "csv"), help="所选片段的导出格式，默认 markdown"
    )
    parser.add_argument("--export", type=Path, help="将所选片段保存到文件；未指定时输出到终端")
    parser.add_argument("--host", default="127.0.0.1", help="网页工作台监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8000, help="网页工作台端口，默认 8000")
    return parser


def _parse_selection(value: str) -> tuple[int, ...]:
    try:
        selections = tuple(int(item.strip()) for item in value.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError("编号必须是以逗号分隔的正整数") from error
    if not selections or any(selection < 1 for selection in selections):
        raise argparse.ArgumentTypeError("编号必须是以逗号分隔的正整数")
    return selections


def _timestamp(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "未知时间"
    try:
        if not math.isfinite(value) or value < 0:
            return "未知时间"
        milliseconds = round(float(value) * 1000)
    except (OverflowError, ValueError):
        return "未知时间"
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{milliseconds:03}"


def _load_segments(path: Path, parser: argparse.ArgumentParser) -> list[Mapping[str, object]]:
    if not path.is_file():
        parser.error(f"找不到转写文件：{path}")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        parser.error(f"无法读取转写 JSON：{error}")

    raw_segments = record.get("segments") if isinstance(record, Mapping) else record
    if not isinstance(raw_segments, list) or any(
        not isinstance(segment, Mapping) for segment in raw_segments
    ):
        parser.error("转写 JSON 必须是片段列表，或包含 segments 片段列表的对象")
    return raw_segments


def _transcript_search(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    query = args.search.strip() if isinstance(args.search, str) else ""
    speaker = args.speaker.strip() if isinstance(args.speaker, str) else ""
    if not query and not speaker:
        parser.error("转写搜索模式必须提供 --search 和/或 --speaker")
    if args.format is not None and args.select is None:
        parser.error("使用 --format 时必须同时提供 --select")
    if args.export is not None and args.select is None:
        parser.error("使用 --export 时必须同时提供 --select")

    segments = _load_segments(args.transcript, parser)
    hits: list[tuple[int, Mapping[str, object]]] = []
    for segment_index, segment in enumerate(segments):
        segment_speaker = segment.get("speaker")
        speaker_name = segment_speaker.strip() if isinstance(segment_speaker, str) else ""
        if speaker and (speaker_name or "未标注") != speaker:
            continue
        text_value = segment.get("text")
        text = str(text_value) if text_value is not None else ""
        if query and query.casefold() not in text.casefold():
            continue
        hits.append((segment_index, segment))

    if not hits:
        if args.select is not None:
            parser.error("没有找到匹配片段，无法选择或导出")
        print("没有找到匹配片段。")
        return 0

    print(f"找到 {len(hits)} 个匹配片段：")
    for hit_number, (_, segment) in enumerate(hits, start=1):
        start = _timestamp(segment.get("start"))
        end = _timestamp(segment.get("end"))
        speaker_value = segment.get("speaker")
        speaker_name = speaker_value.strip() if isinstance(speaker_value, str) else ""
        text_value = segment.get("text")
        text = str(text_value) if text_value is not None else ""
        print(f"{hit_number}. [{start}–{end}] {speaker_name or '未标注'}：{text}")

    if args.select is None:
        return 0

    selected_source_indices: list[int] = []
    for hit_number in args.select:
        if hit_number > len(hits):
            parser.error(f"命中编号超出范围：{hit_number}（共 {len(hits)} 个命中）")
        source_index = hits[hit_number - 1][0]
        if source_index not in selected_source_indices:
            selected_source_indices.append(source_index)

    from .transcript_segment_export import render_selected_segments

    content = render_selected_segments(
        segments, selected_source_indices, args.format or "markdown"
    )
    if args.export is None:
        print(content, end="" if content.endswith("\n") else "\n")
        return 0

    try:
        if args.export.resolve() == args.transcript.resolve() or (
            args.export.exists() and args.export.samefile(args.transcript)
        ):
            parser.error("导出文件不能覆盖原始转写 JSON，请选择其他路径")
        args.export.parent.mkdir(parents=True, exist_ok=True)
        args.export.write_text(content, encoding="utf-8", newline="")
    except OSError as error:
        print(f"无法保存导出文件：{error}", file=sys.stderr)
        return 1
    print(f"已导出 {len(selected_source_indices)} 个片段到：{args.export}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

    if args.transcript is not None:
        if args.input is not None or args.output is not None:
            parser.error("转写搜索模式不能同时使用 --input 或 --output")
        return _transcript_search(args, parser)

    if any(
        (
            args.search is not None,
            args.speaker is not None,
            args.select is not None,
            args.format is not None,
            args.export is not None,
        )
    ):
        parser.error("使用搜索选项时必须提供 --transcript")

    if (args.input is None) != (args.output is None):
        parser.error("转写模式必须同时提供 --input 和 --output")

    if args.input is None:
        from .web import serve

        serve(host=args.host, port=args.port)
        return 0

    if not args.input.is_file():
        parser.error(f"找不到输入文件：{args.input}")

    from .transcription import transcribe_audio

    print(f"正在转写：{args.input}")
    try:
        segments = transcribe_audio(args.input)
    except Exception as error:  # noqa: BLE001 - native model and decoder errors vary.
        print(f"转写失败：{error}", file=sys.stderr)
        return 1

    try:
        args.output.mkdir(parents=True, exist_ok=True)
        for format_name in ("markdown", "html", "txt", "srt", "vtt", "json"):
            content = render_export(segments, format_name)
            suffix = "md" if format_name == "markdown" else format_name
            (args.output / f"transcript.{suffix}").write_text(content, encoding="utf-8")
    except OSError as error:
        print(f"无法保存转写文件：{error}", file=sys.stderr)
        return 1
    print(f"转写完成，共 {len(segments)} 段，文件已保存到：{args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
