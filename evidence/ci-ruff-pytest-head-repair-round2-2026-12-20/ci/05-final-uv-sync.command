export TMPDIR="${TMPDIR:?}/meeting-ruff-pytest-head-repair-final-20261220"
export UV_PROJECT_ENVIRONMENT="$TMPDIR/venv"
export UV_CACHE_DIR="$TMPDIR/uv-cache"
uv sync --locked
