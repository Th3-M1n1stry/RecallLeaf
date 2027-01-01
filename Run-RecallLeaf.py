"""Windows/source launcher for RecallLeaf 0.6.1 (Desktop Client + Lightweight Web + Restore Wizard).

Run from a fully extracted program folder. Isolated Python (`-I -S -B`) ignores
user-global site packages; only this application folder is added to `sys.path`.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
for _stream in (sys.stdout, sys.stderr):
    _reconf = getattr(_stream, "reconfigure", None)
    if callable(_reconf):
        try:
            _reconf(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            pass

if __name__ == "__main__":
    args = list(sys.argv[1:])
    if args and args[0] == "--restore-wizard":
        from Restore_RecallLeaf import run

        raise SystemExit(run(args[1:]))
    if args and args[0] == "--desktop":
        from public_memory.desktop import main as desktop_main

        raise SystemExit(desktop_main(args[1:]))
    if args and args[0] == "--web":
        from public_memory.server import main as web_main

        web_main(args[1:])
        raise SystemExit(0)
    if args and args[0] == "--create-icon":
        from public_memory.desktop import main as desktop_main

        raise SystemExit(desktop_main(args))
    from public_memory.server import main

    main(args)
