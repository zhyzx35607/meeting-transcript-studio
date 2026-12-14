"""使用真实 Chromium 页面验证会议行动项的保存、恢复、来源定位与导出。

运行前请在临时目录安装锁定依赖，并复用已安装的 Chromium：
    uv sync --locked --extra browser-smoke
    PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright" uv run --locked python scripts/smoke_ci_transcript_recovery.py

脚本会在 TMPDIR 下生成独立证据目录，不访问真实录音或转写服务。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import traceback
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path

from smoke_action_items import run

ROOT = Path(__file__).resolve().parents[1]


def git_output(*arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def capture_diff(evidence_dir: Path) -> None:
    if git_output("status", "--porcelain"):
        tracked = subprocess.run(
            ["git", "diff", "--binary", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        diff = tracked.stdout
        untracked_paths = git_output("ls-files", "--others", "--exclude-standard").splitlines()
        for relative_path in untracked_paths:
            untracked = subprocess.run(
                ["git", "diff", "--binary", "--no-index", "/dev/null", relative_path],
                cwd=ROOT,
                check=False,
                capture_output=True,
            )
            diff += untracked.stdout
    else:
        committed = subprocess.run(
            ["git", "show", "--format=", "--binary", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        diff = committed.stdout
    (evidence_dir / "changes.diff").write_bytes(diff)


def main() -> None:
    temp_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
    temp_root.mkdir(parents=True, exist_ok=True)
    evidence_dir = Path(
        tempfile.mkdtemp(prefix="meeting-transcript-recovery-evidence-", dir=temp_root)
    )
    started_at = datetime.now(UTC).isoformat()
    run_id = os.environ.get("GITHUB_RUN_ID")
    metadata: dict[str, object] = {
        "status": "running",
        "started_at": started_at,
        "head_sha": git_output("rev-parse", "HEAD"),
        "branch": git_output("branch", "--show-current"),
        "workflow": ".github/workflows/ci.yml",
        "github_actions": {
            "status": "not verified locally; verify this exact head SHA before acceptance",
            "run_id": run_id,
            "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
            "run_url": (
                f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}"
                f"/{os.environ.get('GITHUB_REPOSITORY', 'zhyzx35607/meeting-transcript-studio')}"
                f"/actions/runs/{run_id}"
                if run_id
                else None
            ),
        },
    }
    (evidence_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    capture_diff(evidence_dir)
    log_path = evidence_dir / "recovery-smoke.log"
    try:
        with (
            log_path.open("w", encoding="utf-8") as log_file,
            redirect_stdout(log_file),
            redirect_stderr(log_file),
        ):
            run(offline=True, evidence_dir=evidence_dir)
    except BaseException:
        with log_path.open("a", encoding="utf-8") as log_file:
            traceback.print_exc(file=log_file)
        metadata["status"] = "failed"
        metadata["finished_at"] = datetime.now(UTC).isoformat()
        (evidence_dir / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"恢复冒烟失败；完整证据保留在：{evidence_dir}", file=sys.stderr)
        raise
    metadata["status"] = "passed"
    metadata["finished_at"] = datetime.now(UTC).isoformat()
    (evidence_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"恢复冒烟通过；证据目录：{evidence_dir}")


if __name__ == "__main__":
    main()
