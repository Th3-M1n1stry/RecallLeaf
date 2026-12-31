"""Run the RecallLeaf (续页) scoped MCP stdio adapter."""
from pathlib import Path
import sys

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from public_memory.mcp import main

if __name__ == "__main__":
    raise SystemExit(main())
