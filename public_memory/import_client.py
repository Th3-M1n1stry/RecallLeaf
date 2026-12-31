"""Agent-side helper for a single user-authorized local file; no parsing or traversal."""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import stat
import sys
from .mcp import AdapterError, LocalAPI, MAX_IMPORT_BYTES


def submit(file: Path, mode: str):
    # The Agent supplies exactly one user-authorized input path. No directory scans,
    # symlink following, filename guessing, protocol fallback, or owner credential.
    api = LocalAPI.from_env()
    if file.is_symlink() or not stat.S_ISREG(file.stat().st_mode):
        raise ValueError("select a regular input file")
    with file.open("rb") as stream:
        data = stream.read(MAX_IMPORT_BYTES + 1)
    if not 0 < len(data) <= MAX_IMPORT_BYTES:
        raise ValueError("file is empty or exceeds the local import limit")
    return api.import_data(file.name, base64.b64encode(data).decode("ascii"), mode)


def main():
    parser = argparse.ArgumentParser(description="Submit one owner-authorized local file using the independent Agent import credential.")
    parser.add_argument("--mode", required=True, choices=("original", "text", "records"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(submit(args.file,args.mode)))
    except AdapterError as error:
        # AdapterError carries fixed, non-sensitive messages from the local adapter.
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError):
        # Do not print file paths or the input data.
        print("Cannot submit the selected local file.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
