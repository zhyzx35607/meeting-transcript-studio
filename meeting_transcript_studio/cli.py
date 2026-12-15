"""会议转写工作台命令行入口。"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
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
            "  meeting-transcript-studio --input 会议录音.wav --output ./会议记录\n\n"
            "不带 --input 和 --output 时启动浏览器工作台，可搜索原话、定位回听并整理转写。\n"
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
    parser.add_argument("--host", default="127.0.0.1", help="网页工作台监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8000, help="网页工作台端口，默认 8000")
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
