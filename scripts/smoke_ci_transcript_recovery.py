"""使用真实 Chromium 页面验证会议行动项的保存、恢复、来源定位与导出。

运行前请在临时目录安装锁定依赖，并复用已安装的 Chromium：
    uv sync --locked --extra browser-smoke
    PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright" uv run --locked python scripts/smoke_ci_transcript_recovery.py

脚本会在 TMPDIR 下生成独立证据目录，不访问真实录音或转写服务。
"""

from __future__ import annotations

import hashlib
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


def select_diff_base() -> tuple[str, str]:
    """Choose the best available committed baseline for the evidence diff."""
    for ref in ("origin/main", "main", "HEAD^"):
        result = subprocess.run(
            ["git", "merge-base", "HEAD", ref],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        base_sha = result.stdout.strip()
        if result.returncode == 0 and base_sha:
            return ref, base_sha

    empty_tree = git_output("hash-object", "-t", "tree", "/dev/null")
    return "empty-tree", empty_tree


def capture_diff(evidence_dir: Path) -> tuple[str, str, str]:
    base_ref, base_sha = select_diff_base()
    tracked = subprocess.run(
        ["git", "diff", "--binary", base_sha],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    diff_parts = [tracked.stdout]
    untracked_result = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    untracked_paths = untracked_result.stdout.split(b"\0")
    for raw_path in untracked_paths:
        if not raw_path:
            continue
        relative_path = os.fsdecode(raw_path)
        untracked = subprocess.run(
            ["git", "diff", "--binary", "--no-index", "/dev/null", relative_path],
            cwd=ROOT,
            check=False,
            capture_output=True,
        )
        if untracked.returncode not in {0, 1}:
            raise RuntimeError(
                f"采集未跟踪文件差异失败：{relative_path}: "
                f"{untracked.stderr.decode(errors='replace')}"
            )
        diff_parts.append(untracked.stdout)
    diff = b"\n".join(part.rstrip(b"\n") for part in diff_parts if part)
    diff_path = evidence_dir / "changes.diff"
    diff_path.write_bytes(diff + (b"\n" if diff else b""))
    return base_ref, base_sha, hashlib.sha256(diff_path.read_bytes()).hexdigest()


def capture_prior_logs(evidence_dir: Path) -> list[str]:
    source_dir = os.environ.get("MTS_RECOVERY_BEFORE_LOG_DIR")
    if not source_dir:
        return []
    source = Path(source_dir).resolve()
    if not source.is_dir():
        raise FileNotFoundError(f"修复前日志目录不存在：{source}")
    destination = evidence_dir / "before-logs"
    destination.mkdir()
    copied: list[str] = []
    for path in sorted(source.glob("*.log")):
        content = path.read_text(encoding="utf-8", errors="replace")
        content = content.replace(str(ROOT), "[项目根目录]")
        content = content.replace(str(source.parent), "[临时目录]")
        (destination / path.name).write_text(content, encoding="utf-8")
        copied.append(f"before-logs/{path.name}")
    return copied


def write_metadata(evidence_dir: Path, metadata: dict[str, object]) -> None:
    (evidence_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def redact_local_paths(value: str, temporary_root: Path) -> str:
    return value.replace(str(ROOT), "[项目根目录]").replace(
        str(temporary_root), "[临时目录]"
    )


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
        "diff_base_ref": None,
        "diff_base_sha": None,
        "diff_sha256": None,
        "before_logs": [],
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
    log_path = evidence_dir / "recovery-smoke.log"
    write_metadata(evidence_dir, metadata)
    try:
        metadata["before_logs"] = capture_prior_logs(evidence_dir)
        (
            metadata["diff_base_ref"],
            metadata["diff_base_sha"],
            metadata["diff_sha256"],
        ) = capture_diff(evidence_dir)
        write_metadata(evidence_dir, metadata)
        with (
            log_path.open("w", encoding="utf-8") as log_file,
            redirect_stdout(log_file),
            redirect_stderr(log_file),
        ):
            run(offline=True, evidence_dir=evidence_dir)
    except BaseException as error:
        with log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(redact_local_paths(traceback.format_exc(), temp_root))
        metadata["status"] = "failed"
        metadata["failure"] = redact_local_paths(
            f"{type(error).__name__}: {error}", temp_root
        )
        metadata["finished_at"] = datetime.now(UTC).isoformat()
        write_metadata(evidence_dir, metadata)
        print(f"恢复冒烟失败；完整证据保留在：{evidence_dir}", file=sys.stderr)
        raise
    metadata["status"] = "passed"
    metadata["finished_at"] = datetime.now(UTC).isoformat()
    write_metadata(evidence_dir, metadata)
    print(f"恢复冒烟通过；证据目录：{evidence_dir}")


if __name__ == "__main__":
    main()
