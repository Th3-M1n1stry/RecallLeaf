#!/usr/bin/env sh
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

PY_BIN=""
if command -v python3 >/dev/null 2>&1; then
  if python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY_BIN="python3"
  fi
fi
if [ -z "$PY_BIN" ] && command -v python >/dev/null 2>&1; then
  if python -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY_BIN="python"
  fi
fi

if [ -z "$PY_BIN" ]; then
  printf '\n[续页 RecallLeaf] 未检测到 Python 3.11 或更高版本。\n' >&2
  printf '请先安装 Python 3.11+（例如 macOS 使用 brew install python 或访问 https://www.python.org/downloads/），\n' >&2
  printf '安装完成后重新运行 ./start-recallleaf.sh 即可。\n\n' >&2
  exit 1
fi

printf '========================================================\n'
printf '  续页 RecallLeaf · 本地优先个人记忆层\n'
printf '  提示：使用期间请保持此终端开启；误关网页输入 o 回车重开，\n'
printf '        输入 q 回车或按 Ctrl+C 安全退出。\n'
printf '========================================================\n\n'

exec "$PY_BIN" -m public_memory "$@"
