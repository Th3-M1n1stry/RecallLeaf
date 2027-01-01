"""Friendly offline snapshot restore wizard (GUI when Tk is available, CLI fallback).

Always delegates actual restoration to `public_memory/snapshot.py` so every
offline lock, archive-identity, manifest, SHA-256, pre-rollback backup, and
token non-resurrection check remains enforced.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from public_memory.restore_gui import can_launch_tk, run_gui
from public_memory.server import default_database


def _snap_command(*args: str):
    script = Path(__file__).resolve().parent / "public_memory" / "snapshot.py"
    return [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(script), *args]


def run_cli(data: Path | None = None, preselect_snapshot_id: str | None = None) -> int:
    print("请先退出续页（桌面端请在系统托盘右键选择「退出续页」，或原启动窗口输入 q 后按回车）。")
    if data is None:
        suggested = default_database()
        print(f"默认档案：{suggested}")
        try:
            selection = input("回车选择默认档案；若是其他档案，请粘贴完整文件路径：").strip().strip('"')
        except (KeyboardInterrupt, EOFError):
            return 0
        data = Path(selection) if selection else suggested
    data = data.expanduser().absolute()
    if not data.is_file() or data.is_symlink():
        print("没有找到可恢复的档案文件，或所选路径不是普通文件。未进行任何恢复。")
        return 1
    print(f"当前目标档案：{data}")
    result = subprocess.run(
        _snap_command("list", "--data", str(data)),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        print(result.stderr or result.stdout)
        print("无法列出快照，请确认原程序已退出、档案路径正确。没有进行恢复。")
        return 1
    try:
        snapshots = [s for s in json.loads(result.stdout).get("snapshots", []) if s.get("exists")]
    except (ValueError, TypeError, AttributeError):
        print("无法读取快照清单，未进行恢复。")
        return 1
    snapshots.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    if not snapshots:
        print("此档案尚无可恢复的快照。未修改档案。")
        return 0
    snap = None
    if preselect_snapshot_id:
        for item in snapshots:
            if item.get("id") == preselect_snapshot_id:
                snap = item
                break
    if snap is None:
        print("请选择要恢复到的快照（最新在前）：")
        for index, item in enumerate(snapshots, 1):
            print(
                f"  {index}. {item.get('created_at', '?')}  "
                f"{item.get('note') or item.get('reason') or ''}  "
                f"{item.get('counts', {}).get('records', '?')} 条记录"
            )
        try:
            choice = input("输入序号后回车；直接回车取消：").strip()
            if not choice:
                print("已取消，未修改档案。")
                return 0
            index = int(choice)
            if index < 1 or index > len(snapshots):
                raise ValueError()
            snap = snapshots[index - 1]
        except (KeyboardInterrupt, EOFError, ValueError):
            print("未选择有效快照，已取消恢复。")
            return 0
    print("\n将恢复以下快照：")
    print(f"  档案：{data}")
    print(f"  时间：{snap.get('created_at', '?')} / {snap.get('note') or ''}")
    print("恢复会替换当前档案状态；续页会先保存回退前的保护快照。旧助手授权与令牌绝不会复活。")
    try:
        confirmed = input("确认已关闭续页并要执行恢复，请输入 RESTORE：").strip()
    except (KeyboardInterrupt, EOFError):
        return 0
    if confirmed != "RESTORE":
        print("已取消，未修改档案。")
        return 0
    code = subprocess.run(
        _snap_command(
            "restore",
            snap["id"],
            "--data",
            str(data),
            "--archive-id",
            snap["archive_id"],
            "--yes",
        )
    ).returncode
    print(
        "恢复完成。可重新双击 Start-RecallLeaf-Desktop.cmd 或 Start-RecallLeaf.cmd。"
        if code == 0
        else "恢复未完成，请检查上方提示。请勿手动删除档案或备份文件。"
    )
    return code


def run(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass
    parser = argparse.ArgumentParser(description="续页 · 本机快照离线安全恢复向导")
    parser.add_argument("--data", type=Path, help="明确指定待恢复的本机档案")
    parser.add_argument("--snapshot-id", default=None, help="预选要恢复的快照编号")
    parser.add_argument("--cli", action="store_true", help="强制使用终端命令行恢复向导")
    opts = parser.parse_args(argv)
    if not opts.cli and can_launch_tk():
        try:
            return run_gui(opts.data, preselect_snapshot_id=opts.snapshot_id)
        except Exception:
            pass
    return run_cli(opts.data, preselect_snapshot_id=opts.snapshot_id)


if __name__ == "__main__":
    raise SystemExit(run())
