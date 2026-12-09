"""会议转写工作台命令行入口。"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from .exporters import render_export


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meeting-transcript-studio",
        description="在本机转写、校对并导出会议录音。",
    )
    parser.add_argument("--input", type=Path, help="要转写的音频或视频文件")
    parser.add_argument("--output", type=Path, help="导出文件的目录")
    parser.add_argument("--host", default="127.0.0.1", help="本地网页监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8000, help="本地网页端口，默认 8000")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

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
    segments = transcribe_audio(args.input)
    args.output.mkdir(parents=True, exist_ok=True)
    for format_name in ("markdown", "txt", "srt", "vtt", "json"):
        content = render_export(segments, format_name)
        suffix = "md" if format_name == "markdown" else format_name
        (args.output / f"transcript.{suffix}").write_text(content, encoding="utf-8")
    print(f"转写完成，共 {len(segments)} 段，文件已保存到：{args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
