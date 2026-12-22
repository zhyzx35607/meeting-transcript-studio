"""在临时会议库中启动行动项合成样例的正式工作台。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from meeting_transcript_studio.cli import main as app_main

EXAMPLE_DIR = Path(__file__).resolve().parent
RECORDING = EXAMPLE_DIR.parents[1] / "tests" / "fixtures" / "short.wav"


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="使用本地合成转写体验行动项，无需外部服务。")
    parser.add_argument("--host", default="127.0.0.1", help="网页监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=8765, help="网页监听端口，默认 8765")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="meeting-action-items-demo-") as temporary:
        data_dir = Path(temporary) / "meeting-data"
        meeting_dir = data_dir / "meetings" / uuid.uuid4().hex
        meeting_dir.mkdir(parents=True)
        record = json.loads((EXAMPLE_DIR / "transcript.json").read_text(encoding="utf-8"))
        shutil.copyfile(RECORDING, meeting_dir / record["audio_source"])
        (meeting_dir / "transcript.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        previous_data_dir = os.environ.get("MTS_DATA_DIR")
        os.environ["MTS_DATA_DIR"] = str(data_dir)
        try:
            print(f"打开本地工作台 http://{args.host}:{args.port}", flush=True)
            print("在“跨会议搜索”中搜索“预算方案”，点击结果打开合成样例会议。", flush=True)
            print("在行动项区域生成候选，勾选后确认加入。", flush=True)
            print("Ctrl+C 退出后自动清理临时会议数据。", flush=True)
            return app_main(["--host", args.host, "--port", str(args.port)])
        finally:
            if previous_data_dir is None:
                os.environ.pop("MTS_DATA_DIR", None)
            else:
                os.environ["MTS_DATA_DIR"] = previous_data_dir


if __name__ == "__main__":
    raise SystemExit(run())
