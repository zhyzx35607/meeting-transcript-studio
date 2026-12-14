#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

: "${TMPDIR:?请先将 TMPDIR 设置为临时目录}"
export UV_PROJECT_ENVIRONMENT="${TMPDIR%/}/meeting-transcript-studio-smoke-venv"
export MTS_REQUIRE_BROWSER_SMOKE=1

exec uv run --locked --extra browser-smoke pytest -q tests/test_speaker_merge_web.py tests/test_speaker_merge_browser.py "$@"
