#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PY_BIN=""
for candidate in python3.13 python3.12 python3.11 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
      PY_BIN="$candidate"
      break
    fi
  fi
done

if [ -z "$PY_BIN" ]; then
  echo "[续页 RecallLeaf] 未找到 Python 3.11 或更高版本。请先安装 Python 3.11+ 后重试。" >&2
  exit 1
fi

MODE="desktop"
ARGS=()
for arg in "$@"; do
  if [ "$arg" = "--web" ]; then
    MODE="web"
  elif [ "$arg" = "--desktop" ]; then
    MODE="desktop"
  else
    ARGS+=("$arg")
  fi
done

if [ "$MODE" = "web" ]; then
  exec "$PY_BIN" -I -S -B "$SCRIPT_DIR/Run-RecallLeaf.py" --web ${ARGS[@]+"${ARGS[@]}"}
else
  exec "$PY_BIN" -I -S -B "$SCRIPT_DIR/Run-RecallLeaf.py" --desktop ${ARGS[@]+"${ARGS[@]}"}
fi
