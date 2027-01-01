"""Lightweight graphical offline snapshot restore wizard for RecallLeaf.

Uses Python's standard-library Tkinter when a graphical display is available,
and falls back cleanly to the CLI wizard on headless systems or Windows
embeddable Python builds without Tk. Always delegates actual restoration to
`public_memory/snapshot.py` so every offline lock, archive-identity, manifest,
SHA-256, pre-rollback backup, and token-non-resurrection invariant stays intact.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from .server import default_database


def _snap_command(*args: str) -> list[str]:
    script = Path(__file__).resolve().parent / "snapshot.py"
    return [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(script), *args]


def load_verified_snapshots(data_path: Path) -> tuple[list[dict], str | None]:
    """Query snapshot list for `data_path` via the canonical offline snapshot tool."""
    res = subprocess.run(
        _snap_command("list", "--data", str(data_path)),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        return [], (res.stderr or res.stdout or "无法列出快照").strip()
    try:
        items = [s for s in json.loads(res.stdout).get("snapshots", []) if s.get("exists")]
    except (ValueError, TypeError, AttributeError):
        return [], "无法解析快照清单"
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items, None


def build_canonical_restore_command(data_path: Path, snap_id: str, archive_id: str) -> list[str]:
    return _snap_command(
        "restore",
        snap_id,
        "--data",
        str(Path(data_path).expanduser().resolve()),
        "--archive-id",
        archive_id,
        "--yes",
    )


def is_valid_confirmation(text: str) -> bool:
    return isinstance(text, str) and text.strip() == "RESTORE"


def run_restore_subprocess(data_path: Path, snap_id: str, archive_id: str) -> tuple[int, str]:
    res = subprocess.run(
        build_canonical_restore_command(data_path, snap_id, archive_id),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")
    return res.returncode, output.strip()


def can_launch_tk() -> bool:
    if os.environ.get("RECALLLEAF_CLI_RESTORE") == "1":
        return False
    if os.name != "nt" and sys.platform != "darwin" and not os.environ.get("DISPLAY"):
        return False
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:
        return False


def run_gui(data_path: Path | None = None, preselect_snapshot_id: str | None = None) -> int:
    """Open the forest-green Tkinter offline restore wizard."""
    import tkinter as tk
    from tkinter import filedialog, messagebox

    target = (data_path or default_database()).expanduser().absolute()
    root = tk.Tk()
    root.title("续页 RecallLeaf · 本机快照离线安全恢复向导")
    root.geometry("760x580")
    root.minsize(680, 520)
    root.configure(bg="#FAF8F3")

    paper = "#FAF8F3"
    surface = "#FFFEFA"
    ink = "#1C2420"
    muted = "#526058"
    forest = "#1F4E3D"
    sage = "#EBF2EC"
    bronze = "#9A6B2F"

    snapshots_ref: list[dict] = []
    exit_code = {"value": 0}

    header = tk.Frame(root, bg=forest, padx=18, pady=14)
    header.pack(fill="x")
    tk.Label(
        header,
        text="续页 RecallLeaf · 离线安全恢复向导",
        bg=forest,
        fg="#FFFFFF",
        font=("Microsoft YaHei UI", 14, "bold"),
        anchor="w",
    ).pack(fill="x")
    tk.Label(
        header,
        text="恢复前会校验清单与 SHA-256 并自动留存回退前备份；旧 AI 助手令牌与历史授权绝不会复活。",
        bg=forest,
        fg="#DDE9E2",
        font=("Microsoft YaHei UI", 9),
        anchor="w",
    ).pack(fill="x", pady=(4, 0))

    body = tk.Frame(root, bg=paper, padx=18, pady=14)
    body.pack(fill="both", expand=True)

    # Archive path row
    path_row = tk.Frame(body, bg=paper)
    path_row.pack(fill="x", pady=(0, 10))
    tk.Label(path_row, text="目标本机档案：", bg=paper, fg=ink, font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
    path_var = tk.StringVar(value=str(target))
    path_entry = tk.Entry(path_row, textvariable=path_var, bg=surface, fg=ink, relief="solid", bd=1)
    path_entry.pack(side="left", fill="x", expand=True, padx=8)

    status_var = tk.StringVar(value="请先确认续页主程序已完全退出（系统托盘右键 -> 退出续页），再选择下方快照。")

    list_frame = tk.Frame(body, bg=surface, highlightbackground="#DDD8CE", highlightthickness=1)
    list_frame.pack(fill="both", expand=True, pady=(0, 10))
    listbox = tk.Listbox(
        list_frame,
        bg=surface,
        fg=ink,
        selectbackground=forest,
        selectforeground="#FFFFFF",
        font=("Microsoft YaHei UI", 10),
        relief="flat",
        activestyle="none",
    )
    scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=listbox.yview)
    listbox.configure(yscrollcommand=scrollbar.set)
    listbox.pack(side="left", fill="both", expand=True, padx=8, pady=8)
    scrollbar.pack(side="right", fill="y")

    def refresh_list():
        listbox.delete(0, "end")
        snapshots_ref.clear()
        p = Path(path_var.get().strip().strip('"')).expanduser().absolute()
        if not p.is_file() or p.is_symlink():
            status_var.set("未找到有效档案文件，请选择正确的 memory.sqlite3 档案文件。")
            return
        items, err = load_verified_snapshots(p)
        if err:
            status_var.set(f"读取快照失败：{err}")
            return
        if not items:
            status_var.set("该档案当前没有可恢复的快照。")
            return
        snapshots_ref.extend(items)
        sel_idx = 0
        for idx, s in enumerate(items):
            cnt = (s.get("counts") or {}).get("records", "?")
            note = s.get("note") or s.get("reason") or "本机快照"
            listbox.insert("end", f"{s.get('created_at', '?')}  |  {note}  |  {cnt} 条记录  [{s.get('id', '')}]")
            if preselect_snapshot_id and s.get("id") == preselect_snapshot_id:
                sel_idx = idx
        listbox.selection_set(sel_idx)
        listbox.see(sel_idx)
        status_var.set(f"已加载 {len(items)} 份本机快照。恢复前请确保续页服务已停止。")

    def pick_file():
        chosen = filedialog.askopenfilename(
            title="选择续页本机档案（memory.sqlite3）",
            initialdir=str(target.parent if target.parent.exists() else Path.home()),
            filetypes=[("SQLite 档案", "*.sqlite3 *.db"), ("全部文件", "*.*")],
        )
        if chosen:
            path_var.set(chosen)
            refresh_list()

    tk.Button(path_row, text="选择档案...", command=pick_file, bg=sage, fg=forest, relief="flat", padx=10).pack(side="left", padx=(0, 6))
    tk.Button(path_row, text="刷新快照", command=refresh_list, bg=surface, fg=ink, relief="solid", bd=1, padx=8).pack(side="left")

    # Confirmation row
    warn_box = tk.Frame(body, bg="#FBF5EA", highlightbackground=bronze, highlightthickness=1, padx=12, pady=8)
    warn_box.pack(fill="x", pady=(0, 10))
    tk.Label(
        warn_box,
        text="安全确认：输入 RESTORE 后方可恢复。恢复将替换当前档案（并自动留存回退前备份），且所有旧 AI 助手令牌均已作废。",
        bg="#FBF5EA",
        fg=ink,
        font=("Microsoft YaHei UI", 9),
        wraplength=690,
        justify="left",
    ).pack(fill="x")

    confirm_row = tk.Frame(body, bg=paper)
    confirm_row.pack(fill="x", pady=(0, 8))
    tk.Label(confirm_row, text="请输入 RESTORE 确认：", bg=paper, fg=ink, font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
    confirm_var = tk.StringVar()
    tk.Entry(confirm_row, textvariable=confirm_var, width=18, bg=surface, fg=ink, relief="solid", bd=1).pack(side="left", padx=8)

    def do_restore():
        if confirm_var.get().strip() != "RESTORE":
            messagebox.showwarning("需要安全确认", "请先在输入框中完整输入大写 RESTORE 再执行恢复。")
            return
        sel = listbox.curselection()
        if not sel:
            messagebox.showwarning("未选择快照", "请先在列表中选中一份要恢复的快照。")
            return
        snap = snapshots_ref[sel[0]]
        p = Path(path_var.get().strip().strip('"')).expanduser().absolute()
        code, out = run_restore_subprocess(p, snap["id"], snap["archive_id"])
        exit_code["value"] = code
        if code == 0:
            status_var.set("恢复完成！请重新双击启动续页 RecallLeaf，并按需重新授权 AI 助手。")
            messagebox.showinfo(
                "恢复成功",
                "本机档案已安全恢复，并已自动留存回退前保护备份。\n"
                "出于安全原则，旧 AI 助手令牌与授权均未复活。\n\n"
                "现在可以关闭本窗口并重新启动续页。",
            )
            refresh_list()
        else:
            status_var.set("恢复被安全阻止或未完成，原有档案未受损。")
            messagebox.showerror("恢复未完成", f"离线恢复未执行，请确认续页已完全退出后再试。\n\n详情：\n{out[:700]}")

    tk.Button(confirm_row, text="执行离线安全恢复", command=do_restore, bg=forest, fg="#FFFFFF", font=("Microsoft YaHei UI", 10, "bold"), relief="flat", padx=14, pady=4).pack(side="right")
    tk.Button(confirm_row, text="取消退出", command=root.destroy, bg=surface, fg=muted, relief="solid", bd=1, padx=10, pady=4).pack(side="right", padx=(0, 8))

    tk.Label(body, textvariable=status_var, bg=paper, fg=muted, font=("Microsoft YaHei UI", 9), anchor="w", wraplength=710, justify="left").pack(fill="x")

    refresh_list()
    root.mainloop()
    return exit_code["value"]


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass
    parser = argparse.ArgumentParser(description="RecallLeaf graphical offline snapshot restore wizard.")
    parser.add_argument("--data", type=Path, default=None, help="Target SQLite archive path.")
    parser.add_argument("--snapshot-id", default=None, help="Optional snapshot ID to preselect.")
    options = parser.parse_args(argv)
    if not can_launch_tk():
        print("当前环境无图形界面或未启用 Tk，请改用命令行恢复向导 Restore_RecallLeaf.py --cli。", file=sys.stderr)
        return 1
    return run_gui(options.data, preselect_snapshot_id=options.snapshot_id)


if __name__ == "__main__":
    raise SystemExit(main())
