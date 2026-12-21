"""在隔离的临时会议库中启动预置会议样例。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from meeting_transcript_studio.cli import main as app_main

EXAMPLE_DIR = Path(__file__).resolve().parents[1] / "examples" / "first_run"
SAMPLE_MEETING_NAME = "预置样例（非 ASR 结果）·首次体验演示会议"
SAMPLE_KEYWORD = "发布计划"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="使用本地预置会议样例启动正式工作台，无需转写模型或外部服务。"
    )
    parser.add_argument("--host", default="127.0.0.1", help="网页监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8765, help="网页监听端口，默认 8765")
    return parser


def run(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="meeting-first-run-") as temporary_dir:
        data_dir = Path(temporary_dir) / "meeting-data"
        meeting_dir = data_dir / "meetings" / uuid.uuid4().hex
        meeting_dir.mkdir(parents=True)
        record = json.loads((EXAMPLE_DIR / "transcript.json").read_text(encoding="utf-8"))
        audio_name = str(record["audio_source"])
        shutil.copy2(EXAMPLE_DIR / audio_name, meeting_dir / audio_name)
        record["meeting_name"] = SAMPLE_MEETING_NAME
        (meeting_dir / "transcript.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        previous_data_dir = os.environ.get("MTS_DATA_DIR")
        os.environ["MTS_DATA_DIR"] = str(data_dir)
        try:
            print(f"本地样例工作台：http://{args.host}:{args.port}", flush=True)
            print(f"示例关键词：{SAMPLE_KEYWORD}", flush=True)
            print("退出方式：按 Ctrl+C；临时样例数据随后自动清理。", flush=True)
            return app_main(["--host", args.host, "--port", str(args.port)])
        finally:
            if previous_data_dir is None:
                os.environ.pop("MTS_DATA_DIR", None)
            else:
                os.environ["MTS_DATA_DIR"] = previous_data_dir


if __name__ == "__main__":
    raise SystemExit(run())
