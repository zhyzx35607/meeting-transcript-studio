#!/usr/bin/env bash
set -euo pipefail

# 使用预置 WAV 和转写数据启动真实工作台，不下载或运行语音识别模型。
repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

: "${TMPDIR:?请先将 TMPDIR 设置为临时目录}"
export UV_PROJECT_ENVIRONMENT="${TMPDIR%/}/meeting-transcript-studio-smoke-venv"
export MTS_REQUIRE_BROWSER_SMOKE=1
export MTS_SMOKE_EVIDENCE_DIR="${TMPDIR%/}/meeting-transcript-studio-smoke-evidence"

exec uv run --locked --extra browser-smoke pytest -q -s tests/test_speaker_stats_web.py "$@"
