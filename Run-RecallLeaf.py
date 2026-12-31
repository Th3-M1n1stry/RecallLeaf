"""Windows/source launcher. Run from a fully extracted program folder."""
from pathlib import Path
import sys

# Isolated Python ignores the user's global packages and environment; invite
# only this application folder into the standard interpreter's module path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--restore-wizard":
        from Restore_RecallLeaf import run
        raise SystemExit(run(sys.argv[2:]))
    from public_memory.server import main
    main()

