"""RecallLeaf lightweight desktop shell sharing the exact local archive core and UI.

Design principles:
- Zero mandatory third-party dependencies: runs out-of-the-box on Windows with
  Python 3.11+ using a standalone chromeless app window (Edge/Chrome `--app`)
  paired with the pure-Win32 `ctypes` system tray, OR upgrades seamlessly to an
  embedded native WebView window when optional `pywebview` is installed.
- Single-instance activation: a second desktop launch for the same database
  activates the existing window via a loopback-only per-instance wake nonce
  (never writing `owner_token` to disk) instead of clobbering or erroring.
- Preserves lightweight browser mode (`--web`) and every security invariant.
"""
from __future__ import annotations

import argparse
import hmac
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
import webbrowser

from . import __version__
from .desktop_icon import ensure_desktop_icon
from .desktop_tray import TrayController
from .server import (
    MemoryHTTPServer,
    _is_port_unavailable_error,
    default_database,
)
from .snapshot import create_snapshot, verify_snapshot

WINDOW_MODES = ("auto", "webview", "app", "browser", "headless")


def instance_file_path(db_path: Path, port: int) -> Path:
    return Path(db_path).expanduser().absolute().parent / f".recallleaf-desktop-{int(port)}.json"


def _write_private_json(path: Path, payload: dict) -> None:
    if path.is_symlink():
        raise ValueError("instance file may not be a symbolic link")
    tmp = path.parent / f".{path.name}.tmp.{os.getpid()}"
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if os.name == "nt":
        tmp.write_bytes(raw)
        tmp.replace(path)
    else:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, raw)
        finally:
            os.close(fd)
        os.replace(tmp, path)


def find_app_browser_executable() -> Path | None:
    """Locate a system-installed Chromium/Edge browser for chromeless `--app` mode."""
    candidates: list[Path] = []
    if os.name == "nt":
        roots = [
            os.environ.get("PROGRAMFILES(X86)", ""),
            os.environ.get("PROGRAMFILES", ""),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        rel_paths = [
            r"Microsoft\Edge\Application\msedge.exe",
            r"Google\Chrome\Application\chrome.exe",
            r"Chromium\Application\chrome.exe",
        ]
        for root in roots:
            if root:
                for rel in rel_paths:
                    candidates.append(Path(root) / rel)
        for name in ("msedge.exe", "chrome.exe"):
            found = shutil.which(name)
            if found:
                candidates.append(Path(found))
    elif sys.platform == "darwin":
        candidates.extend(
            [
                Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            ]
        )
    else:
        for name in ("microsoft-edge", "microsoft-edge-stable", "google-chrome", "chromium", "chromium-browser"):
            found = shutil.which(name)
            if found:
                candidates.append(Path(found))
    for path in candidates:
        if path.is_file():
            return path
    return None


def _windows_app_windows(pid: int) -> list[int]:
    """List visible top-level windows of this session's isolated app process."""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = (enum_proc, wintypes.LPARAM)
    user32.EnumWindows.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.IsWindowVisible.argtypes = (wintypes.HWND,)
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindow.argtypes = (wintypes.HWND, wintypes.UINT)
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    handles = []

    @enum_proc
    def collect(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        # Ignore helper, owned and untitled windows, including background renderers.
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4) and user32.GetWindowTextLengthW(hwnd):
            handles.append(hwnd)
        return True

    user32.EnumWindows(collect, 0)
    return handles


def _focus_windows_app(pid: int) -> bool:
    handles = _windows_app_windows(pid)
    if not handles:
        return False
    import ctypes
    from ctypes import wintypes

    u = ctypes.windll.user32
    u.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
    u.IsIconic.argtypes = (wintypes.HWND,)
    u.IsIconic.restype = wintypes.BOOL
    u.SetForegroundWindow.argtypes = (wintypes.HWND,)
    for hwnd in handles[:1]:
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)  # SW_RESTORE
        u.SetForegroundWindow(hwnd)
    # Windows may restrict foreground activation; never open a duplicate.
    return True


def _post_close_windows_for_pid(pid: int) -> int:
    """Send WM_CLOSE strictly to visible top-level windows owned by this isolated PID."""
    handles = _windows_app_windows(pid)
    if not handles:
        return 0
    import ctypes
    from ctypes import wintypes

    u = ctypes.windll.user32
    u.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    u.PostMessageW.restype = wintypes.BOOL
    closed = 0
    wm_close = 0x0010
    for hwnd in handles:
        try:
            if u.PostMessageW(hwnd, wm_close, 0, 0):
                closed += 1
        except Exception:
            continue
    return closed


def _terminate_isolated_proc_tree_nt(pid: int) -> bool:
    """Terminate strictly a tracked RecallLeaf isolated app PID and its child tree on Windows."""
    if os.name != "nt" or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        kwargs: dict = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "timeout": 4.0,
        }
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if create_no_window:
            kwargs["creationflags"] = create_no_window
        res = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], **kwargs)
        return res.returncode == 0
    except Exception:
        return False


def _parse_isolated_profile_pids_json(
    raw_json: str,
    profile_dir: Path | str,
    session_tag: str | None = None,
    *,
    current_pid: int | None = None,
) -> list[int]:
    """Parse PowerShell Win32_Process JSON and return ONLY main PIDs using RecallLeaf's isolated profile."""
    raw_str = str(profile_dir).strip()
    if not raw_str:
        return []
    # Normalize Windows/POSIX separators case-insensitively without mangling Windows paths on POSIX test hosts
    resolved_variants = {
        raw_str.lower(),
        raw_str.replace("/", "\\").lower(),
        str(Path(raw_str).expanduser().absolute()).lower(),
    }
    if not any("desktop-profile" in v for v in resolved_variants):
        return []
    try:
        data = json.loads(raw_json)
    except Exception:
        return []
    tag_lc = (session_tag or "").lower()
    self_pid = os.getpid() if current_pid is None else current_pid
    rows = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
    pids: list[int] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cmd = str(row.get("CommandLine") or "").lower()
        pid = row.get("ProcessId")
        if not isinstance(pid, int) or pid <= 0 or pid == self_pid:
            continue
        # Must carry our exact isolated profile directory AND either our session tag or --app=
        has_profile = any(
            (f"--user-data-dir={v}" in cmd or f'--user-data-dir="{v}"' in cmd)
            for v in resolved_variants
            if "desktop-profile" in v
        )
        if not has_profile:
            continue
        if "--type=" in cmd:
            # Skip child renderer/GPU helper processes; closing the main isolated browser PID closes them.
            continue
        if (tag_lc and f"--recallleaf-session-id={tag_lc}" in cmd) or "--app=" in cmd:
            pids.append(pid)
    return pids


def _find_isolated_profile_pids_nt(profile_dir: Path, session_tag: str | None = None) -> list[int]:
    """Locate ONLY isolated app browser PIDs launched with this exact RecallLeaf desktop-profile.

    Never matches user's regular browser processes because regular Edge/Chrome never
    carries RecallLeaf's dedicated `--user-data-dir=<profile_dir>` alongside `--app=`.
    """
    if os.name != "nt":
        return []
    resolved = str(Path(profile_dir).expanduser().absolute())
    if not resolved or "desktop-profile" not in resolved.lower():
        return []
    # Use PowerShell CIM query only as a bounded fallback when the initial launcher forwarded & exited.
    ps_script = (
        "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' OR Name='chrome.exe'\" "
        "| Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
    )
    try:
        kwargs: dict = {"capture_output": True, "text": True, "timeout": 4.0}
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if create_no_window:
            kwargs["creationflags"] = create_no_window
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            **kwargs,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
    except Exception:
        return []
    return _parse_isolated_profile_pids_json(res.stdout, resolved, session_tag=session_tag)


def has_pywebview() -> bool:
    return importlib.util.find_spec("webview") is not None


def select_window_backend(requested: str = "auto") -> str:
    if requested not in WINDOW_MODES:
        raise ValueError(f"unsupported window mode: {requested}")
    if requested != "auto":
        return requested
    if has_pywebview():
        return "webview"
    if find_app_browser_executable() is not None:
        return "app"
    return "browser"


def open_folder_in_file_manager(folder: Path) -> bool:
    folder = Path(folder).expanduser().absolute()
    if not folder.exists():
        return False
    try:
        if os.name == "nt":
            os.startfile(str(folder))  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
            return True
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, str(folder)])
            return True
    except Exception:
        return False
    return False


def try_wake_existing_instance(
    db_path: Path,
    port: int,
    *,
    import_files: list[str] | None = None,
    timeout: float = 2.0,
) -> bool:
    """Attempt to activate an already-running RecallLeaf desktop instance for the same DB."""
    info_path = instance_file_path(db_path, port)
    if not info_path.is_file() or info_path.is_symlink():
        return False
    try:
        meta = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(meta, dict):
        return False
    expected_db = str(Path(db_path).expanduser().absolute())
    if meta.get("db_path") != expected_db:
        return False
    wake_nonce = meta.get("wake_nonce")
    actual_port = meta.get("port")
    if not isinstance(wake_nonce, str) or len(wake_nonce) < 16 or not isinstance(actual_port, int):
        return False
    payload = {"import_files": list(import_files or [])}
    req = Request(
        f"http://127.0.0.1:{actual_port}/desktop/wake",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-RecallLeaf-Wake": wake_nonce,
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (URLError, OSError, TimeoutError):
        return False


def _validate_import_file_paths(raw_paths: list[str]) -> list[str]:
    accepted: list[str] = []
    for raw in raw_paths[:12]:
        if not isinstance(raw, str) or not raw.strip():
            continue
        p = Path(raw).expanduser()
        try:
            if p.is_file() and not p.is_symlink():
                accepted.append(str(p.resolve()))
        except OSError:
            continue
    return accepted


class DesktopAppSession:
    """Coordinates local RecallLeaf HTTP core, native desktop window, tray, and safe exit."""

    def __init__(
        self,
        db_path: Path,
        *,
        port: int = 8765,
        window_mode: str = "auto",
        headless_tray: bool = False,
        import_files: list[str] | None = None,
    ):
        self.db_path = Path(db_path).expanduser().absolute()
        self.requested_port = int(port)
        self.window_backend = select_window_backend(window_mode)
        self.headless_tray = headless_tray or self.window_backend == "headless"
        self.wake_nonce = secrets.token_urlsafe(24)
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._window_proc: subprocess.Popen | None = None
        self._app_procs: list[subprocess.Popen] = []
        self._app_profile_dir: Path | None = None
        self._app_session_tag = secrets.token_hex(8)
        self._app_launched = False
        self._window_close_lock = threading.Lock()
        self._webview_window = None
        self._staged_import_files: list[str] = _validate_import_file_paths(import_files or [])
        self.server: MemoryHTTPServer | None = None
        self.tray: TrayController | None = None
        self.icon_path: Path | None = None
        self._instance_path: Path | None = None
        self._window_open_count = 0
        self._window_started_at = 0.0
        self._browser_open_count = 0
        self._restore_handoff_cmd: list[str] | None = None
        self._serving = False
        self._http_thread: threading.Thread | None = None

    @property
    def desktop_url(self) -> str:
        assert self.server is not None
        return self.server.launch_url(desktop=True)

    @property
    def web_url(self) -> str:
        assert self.server is not None
        return self.server.launch_url(desktop=False)

    def close_behavior(self) -> str:
        if self.server is None:
            return "tray"
        prefs = self.server.store.get_ui_preferences()
        val = prefs.get("close_behavior", "tray")
        return val if val in ("tray", "exit") else "tray"

    def desktop_info(self, *, include_paths: bool = False) -> dict:
        with self._lock:
            staged = list(self._staged_import_files)
        info = {
            "active": True,
            "desktop_mode": True,
            "version": __version__,
            "window_backend": self.window_backend,
            "tray_active": bool(self.tray and self.tray.running),
            "tray_backend": self.tray.backend_name if self.tray else "none",
            "close_behavior": self.close_behavior(),
            "restore_wizard_available": True,
            "staged_imports": len(staged),
            "window_open_count": self._window_open_count,
            "browser_open_count": self._browser_open_count,
        }
        if include_paths:
            info["db_path"] = str(self.db_path)
            info["data_dir"] = str(self.db_path.parent)
            info["staged_import_files"] = staged
        return info

    def consume_staged_import_files(self) -> list[dict]:
        """Return metadata (and bounded bytes for small files) of staged OS-dropped files."""
        with self._lock:
            paths = list(self._staged_import_files)
            self._staged_import_files.clear()
        items = []
        for raw in paths:
            p = Path(raw)
            if p.is_file() and not p.is_symlink():
                try:
                    stat = p.stat()
                    items.append({"filename": p.name, "path": str(p), "size": stat.st_size})
                except OSError:
                    continue
        return items

    def verify_wake_nonce(self, provided: str | None) -> bool:
        if not isinstance(provided, str) or not provided:
            return False
        return hmac.compare_digest(provided, self.wake_nonce)

    def handle_wake(self, *, import_files: list[str] | None = None) -> dict:
        valid = _validate_import_file_paths(import_files or [])
        with self._lock:
            if valid:
                self._staged_import_files.extend(valid)
        self.open_window()
        return {"ok": True, "activated": True, "staged_count": len(valid)}

    def _status_snapshot(self) -> dict:
        if self.server is None:
            return {"records": 0, "grants": 0, "agents": 0, "paused": False}
        with self.server.store_lock:
            counts = self.server.store.quick_counts()
        return {
            "records": counts["record_count"],
            "grants": counts["grant_count"],
            "agents": counts["active_agent_count"],
            "paused": bool(counts["paused"]),
            "port": self.server.server_port,
        }

    def start_core(self) -> None:
        if self.db_path.is_symlink():
            raise ValueError("selected database may not be a symbolic link")
        if os.name != "nt":
            os.umask(0o077)
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.icon_path = ensure_desktop_icon(self.db_path.parent)
        self.server = MemoryHTTPServer(
            self.db_path,
            self.requested_port,
            desktop_hooks={
                "info": self.desktop_info,
                "action": self.handle_desktop_action,
                "wake": self.handle_wake,
                "verify_wake": self.verify_wake_nonce,
                "consume_staged_imports": self.consume_staged_import_files,
            },
        )
        self._instance_path = instance_file_path(self.db_path, self.server.server_port)
        _write_private_json(
            self._instance_path,
            {
                "pid": os.getpid(),
                "port": self.server.server_port,
                "db_path": str(self.db_path),
                "wake_nonce": self.wake_nonce,
                "version": __version__,
                "window_backend": self.window_backend,
            },
        )
        self.tray = TrayController(
            on_open_window=self.open_window,
            on_open_web=self.open_web,
            on_toggle_kill_switch=self.toggle_kill_switch,
            on_create_snapshot=self.create_tray_snapshot,
            on_open_data_folder=lambda: open_folder_in_file_manager(self.db_path.parent),
            on_quit=self.request_quit,
            status_provider=self._status_snapshot,
            icon_path=self.icon_path,
        )
        self.tray.start(headless=self.headless_tray)

    def open_window(self) -> None:
        with self._lock:
            self._window_open_count += 1
            if self.window_backend == "headless":
                return
            if self.window_backend == "webview" and self._webview_window is not None:
                try:
                    self._webview_window.show()
                    self._webview_window.restore()
                except Exception:
                    pass
                return
            if self.window_backend == "app":
                current = self._window_proc
                if current is not None and current.poll() is None:
                    if os.name == "nt":
                        if _focus_windows_app(current.pid) or time.monotonic() - self._window_started_at < 4.0:
                            return
                    elif time.monotonic() - self._window_started_at < 4.0:
                        return
                browser = find_app_browser_executable()
                if browser is not None:
                    profile_dir = self.db_path.parent / "desktop-profile"
                    profile_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
                    if os.name != "nt":
                        try:
                            os.chmod(profile_dir, 0o700)
                        except OSError:
                            pass
                    args = [
                        str(browser),
                        f"--app={self.desktop_url}",
                        f"--user-data-dir={profile_dir}",
                        f"--recallleaf-session-id={self._app_session_tag}",
                        "--window-size=1280,860",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-sync",
                        "--disable-background-mode",
                        "--class=RecallLeaf",
                    ]
                    try:
                        proc = subprocess.Popen(args)
                        self._app_profile_dir = profile_dir
                        self._app_launched = True
                        self._app_procs.append(proc)
                        # A live isolated browser may accept new-window requests through
                        # a short-lived forwarding process; keep its main PID in that case.
                        if current is not None and current.poll() is None and os.name == "nt":
                            self._window_started_at = time.monotonic()
                            return
                        self._window_proc = proc
                        self._window_started_at = time.monotonic()
                        threading.Thread(
                            target=self._watch_app_window_exit,
                            args=(proc,),
                            name="recallleaf-window-watch",
                            daemon=True,
                        ).start()
                        return
                    except OSError:
                        pass
            self.open_web()

    def _watch_app_window_exit(self, proc: subprocess.Popen) -> None:
        if os.name == "nt":
            # Chromium may keep its process alive after its last window closes.
            # Observe only windows of our own isolated --app process.
            observed = False
            missing_since = None
            while proc.poll() is None and not self._stop_event.is_set():
                if _windows_app_windows(proc.pid):
                    observed = True
                    missing_since = None
                elif observed:
                    missing_since = missing_since or time.monotonic()
                    if time.monotonic() - missing_since >= 1.5:
                        observed = False
                        missing_since = None
                        if self.close_behavior() == "exit":
                            self.request_quit()
                            return
                time.sleep(0.25)
        else:
            try:
                proc.wait()
            except Exception:
                return
        with self._lock:
            is_current = self._window_proc is proc
            if is_current:
                self._window_proc = None
        if is_current and not self._stop_event.is_set() and self.close_behavior() == "exit":
            self.request_quit()

    def open_web(self) -> None:
        with self._lock:
            self._browser_open_count += 1
        if self.window_backend != "headless" and self.server is not None:
            webbrowser.open(self.web_url)

    def toggle_kill_switch(self) -> bool:
        assert self.server is not None
        st = self.server.store.get_kill_switch()
        new_paused = not bool(st.get("paused", False))
        self.server.store.set_kill_switch(new_paused)
        return new_paused

    def create_tray_snapshot(self) -> dict:
        assert self.server is not None
        return create_snapshot(
            self.db_path,
            reason="manual",
            note="桌面托盘一键安全快照",
        )

    def handle_desktop_action(self, action: str, payload: dict | None = None) -> dict:
        payload = payload or {}
        if action in ("open_browser", "open_web"):
            self.open_web()
            return {"ok": True, "action": action}
        if action == "open_data_folder":
            opened = open_folder_in_file_manager(self.db_path.parent)
            return {"ok": True, "action": "open_data_folder", "opened": opened, "data_dir": str(self.db_path.parent)}
        if action == "minimize_to_tray":
            if self._webview_window is not None:
                try:
                    self._webview_window.hide()
                except Exception:
                    pass
            return {"ok": True, "action": "minimize_to_tray", "tray_active": bool(self.tray and self.tray.running)}
        if action == "quit":
            threading.Timer(0.15, self.request_quit).start()
            return {"ok": True, "action": "quit", "stopping": True}
        if action == "launch_restore":
            snap_id = payload.get("snapshot_id")
            if not isinstance(snap_id, str) or not snap_id.strip():
                raise ValueError("snapshot_id is required")
            # Verify snapshot integrity strictly before handing off to offline restore
            report = verify_snapshot(self.db_path, snap_id.strip())
            if not report.get("ok"):
                raise ValueError("快照完整性校验未通过，已拒绝启动恢复向导")
            repo_root = Path(__file__).resolve().parent.parent
            wizard_script = repo_root / "Restore_RecallLeaf.py"
            executable = sys.executable
            # On the embeddable runtime and headless Windows builds Tk may not
            # exist. The restore wizard then needs a real console for its CLI fallback.
            from .restore_gui import can_launch_tk
            gui_restore = can_launch_tk()
            if os.name == "nt" and not gui_restore:
                console_exe = Path(executable).with_name("python.exe")
                if console_exe.is_file():
                    executable = str(console_exe)
            if wizard_script.is_file():
                cmd = [
                    executable,
                    "-I",
                    "-S",
                    "-B",
                    "-X",
                    "utf8",
                    str(wizard_script),
                    "--data",
                    str(self.db_path),
                    "--snapshot-id",
                    snap_id.strip(),
                ]
            else:
                cmd = [
                    executable,
                    "-m",
                    "public_memory.restore_gui",
                    "--data",
                    str(self.db_path),
                    "--snapshot-id",
                    snap_id.strip(),
                ]
            self._restore_handoff_cmd = cmd
            if self.window_backend != "headless":
                threading.Timer(0.25, self.request_quit).start()
            return {
                "ok": True,
                "action": "launch_restore",
                "snapshot_id": snap_id.strip(),
                "verified": True,
                "handoff_scheduled": True,
            }
        raise ValueError(f"unsupported desktop action: {action}")

    def _launch_restore_after_shutdown(self) -> None:
        cmd = self._restore_handoff_cmd
        if cmd and self.window_backend != "headless":
            try:
                kwargs: dict = {}
                if os.name == "nt":
                    from .restore_gui import can_launch_tk
                    if not can_launch_tk():
                        kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
                    else:
                        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
                else:
                    kwargs["start_new_session"] = True
                subprocess.Popen(cmd, **kwargs)
            except OSError:
                pass

    def close_app_window(
        self,
        *,
        graceful_timeout: float = 2.0,
        force_timeout: float = 1.5,
    ) -> dict:
        """Close ONLY RecallLeaf's own isolated app/webview window without touching user browsers."""
        report = {
            "webview_closed": False,
            "closed_pids": [],
            "terminated_pids": [],
            "profile_fallback_pids": [],
        }
        with self._window_close_lock:
            with self._lock:
                wv = self._webview_window
                self._webview_window = None
                procs: list[subprocess.Popen] = []
                seen_ids: set[int] = set()
                for p in [self._window_proc, *self._app_procs]:
                    if p is not None and id(p) not in seen_ids:
                        seen_ids.add(id(p))
                        procs.append(p)
                self._window_proc = None
                self._app_procs = []
                profile_dir = self._app_profile_dir
                app_launched = self._app_launched
                session_tag = self._app_session_tag
                self._app_launched = False

            if wv is not None:
                try:
                    wv.destroy()
                    report["webview_closed"] = True
                except Exception:
                    pass

            handled_pids: set[int] = set()
            for proc in procs:
                pid = getattr(proc, "pid", None)
                if isinstance(pid, int) and pid > 0:
                    handled_pids.add(pid)
                try:
                    if proc.poll() is not None:
                        continue
                except Exception:
                    continue
                if os.name == "nt" and isinstance(pid, int) and pid > 0:
                    if _post_close_windows_for_pid(pid) > 0:
                        report["closed_pids"].append(pid)
                    deadline = time.monotonic() + max(0.0, graceful_timeout)
                    while proc.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.08)
                if proc.poll() is None:
                    try:
                        proc.terminate()
                        if isinstance(pid, int) and pid > 0:
                            report["terminated_pids"].append(pid)
                    except Exception:
                        pass
                    deadline = time.monotonic() + max(0.0, force_timeout)
                    while proc.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.08)
                if proc.poll() is None:
                    if os.name == "nt" and isinstance(pid, int) and pid > 0:
                        _terminate_isolated_proc_tree_nt(pid)
                    try:
                        if proc.poll() is None:
                            proc.kill()
                    except Exception:
                        pass
                    try:
                        proc.wait(timeout=1.0)
                    except Exception:
                        pass

            # Windows Edge/Chrome may forward `--app` to an existing isolated browser process
            # sharing our dedicated `desktop-profile` directory while the child launcher exits early.
            # Strictly inspect ONLY processes carrying our exact isolated profile directory.
            if os.name == "nt" and app_launched and profile_dir is not None:
                for orphan_pid in _find_isolated_profile_pids_nt(profile_dir, session_tag=session_tag):
                    if orphan_pid in handled_pids:
                        continue
                    report["profile_fallback_pids"].append(orphan_pid)
                    _post_close_windows_for_pid(orphan_pid)
                if report["profile_fallback_pids"]:
                    time.sleep(min(0.6, max(0.0, graceful_timeout)))
                    for orphan_pid in _find_isolated_profile_pids_nt(profile_dir, session_tag=session_tag):
                        if orphan_pid not in handled_pids:
                            _terminate_isolated_proc_tree_nt(orphan_pid)
        return report

    def request_quit(self) -> None:
        self._stop_event.set()
        threading.Thread(
            target=self.close_app_window,
            name="recallleaf-window-close",
            daemon=True,
        ).start()
        srv = self.server
        if srv is not None and (self._serving or getattr(srv, "_serving_active", False)):
            threading.Thread(target=srv.shutdown, daemon=True).start()

    def stop(self) -> None:
        self._stop_event.set()
        self.close_app_window()
        if self.tray is not None:
            self.tray.stop()
        srv = self.server
        http_thread = self._http_thread
        self._http_thread = None
        if srv is not None:
            if self._serving or getattr(srv, "_serving_active", False):
                try:
                    srv.shutdown()
                except Exception:
                    pass
                done_ev = getattr(srv, "_serving_done", None)
                if done_ev is not None:
                    done_ev.wait(timeout=3.0)
            if (
                http_thread is not None
                and http_thread is not threading.current_thread()
                and http_thread.is_alive()
            ):
                http_thread.join(timeout=3.0)
            try:
                srv.server_close()
            except Exception:
                pass
            self.server = None
            self._serving = False
        if self._instance_path is not None:
            try:
                if self._instance_path.exists():
                    self._instance_path.unlink()
            except OSError:
                pass
            self._instance_path = None

    def _serve_http_forever(self, srv: MemoryHTTPServer) -> None:
        self._serving = True
        try:
            srv.serve_forever()
        finally:
            self._serving = False

    def start_http_thread(self) -> threading.Thread:
        """Start the session HTTP loop on a managed daemon thread tracked for race-free shutdown."""
        assert self.server is not None
        srv = self.server
        srv_thread = threading.Thread(
            target=self._serve_http_forever,
            args=(srv,),
            name="recallleaf-desktop-http",
            daemon=True,
        )
        self._http_thread = srv_thread
        srv_thread.start()
        started_ev = getattr(srv, "_serving_started", None)
        if started_ev is not None:
            started_ev.wait(timeout=2.0)
        return srv_thread

    def run_forever(self) -> int:
        self.start_core()
        assert self.server is not None
        srv = self.server
        self.start_http_thread()
        try:
            if self.window_backend == "webview":
                return self._run_pywebview_loop()
            self.open_window()
            print(f"续页 RecallLeaf {__version__} 桌面客户端已启动：{srv.base_url}（模式：{self.window_backend}）")
            print(f"本机档案位置：{self.db_path}")
            if self.tray and self.tray.running and self.tray.backend_name != "headless":
                print("系统托盘图标已启用：关闭窗口将按你的设置最小化到托盘或彻底退出。")
            while not self._stop_event.is_set():
                time.sleep(0.25)
            return 0
        except KeyboardInterrupt:
            return 0
        finally:
            self.stop()
            # The independent wizard cannot run until our database lock and
            # listening socket are released by stop().
            self._launch_restore_after_shutdown()

    def _run_pywebview_loop(self) -> int:
        import webview  # type: ignore[import-not-found]

        session = self

        class _NativeBridge:
            def open_data_folder(self):
                return open_folder_in_file_manager(session.db_path.parent)

            def open_browser(self):
                session.open_web()
                return True

            def quit_app(self):
                session.request_quit()
                return True

        win = webview.create_window(
            f"续页 RecallLeaf {__version__}",
            url=self.desktop_url,
            width=1260,
            height=840,
            min_size=(960, 640),
            background_color="#FAF8F3",
            js_api=_NativeBridge(),
        )
        self._webview_window = win

        def _on_closing():
            if not session._stop_event.is_set() and session.close_behavior() == "tray":
                try:
                    win.hide()
                except Exception:
                    pass
                return False
            session.request_quit()
            return True

        win.events.closing += _on_closing
        webview.start(debug=False)
        session.request_quit()
        return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass
    parser = argparse.ArgumentParser(description="Start RecallLeaf (续页) Desktop Client.")
    parser.add_argument(
        "--data",
        type=Path,
        default=default_database(),
        help="Local SQLite archive path (compatible with 0.2.0 / 0.3.0 databases).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Loopback port (0 chooses an available port).",
    )
    parser.add_argument(
        "--window-mode",
        choices=WINDOW_MODES,
        default="auto",
        help="Desktop window host mode: auto, webview (pywebview), app (Edge/Chrome app window), browser, or headless.",
    )
    parser.add_argument(
        "--import-file",
        action="append",
        default=[],
        help="Stage one or more local files for the owner-confirmed Import Dropzone.",
    )
    parser.add_argument(
        "--create-icon",
        type=Path,
        default=None,
        help="Write the RecallLeaf desktop .ico into the given directory and exit.",
    )
    parser.add_argument("dropped_files", nargs="*", help="Files explicitly dropped on the desktop launcher.")
    options = parser.parse_args(argv)
    options.import_file.extend(options.dropped_files)
    if options.create_icon is not None:
        ico = ensure_desktop_icon(options.create_icon)
        print(str(ico))
        return 0
    if options.data.is_symlink():
        parser.error("selected database may not be a symbolic link")

    # Single-instance check before attempting to bind the exclusive loopback port
    if options.port != 0 and try_wake_existing_instance(
        options.data, options.port, import_files=options.import_file
    ):
        print("续页 RecallLeaf 已在后台运行，已为你呼出原有桌面窗口。")
        return 0

    session = DesktopAppSession(
        options.data,
        port=options.port,
        window_mode=options.window_mode,
        import_files=options.import_file,
    )
    try:
        return session.run_forever()
    except OSError as exc:
        if _is_port_unavailable_error(exc):
            if options.port != 0 and try_wake_existing_instance(
                options.data, options.port, import_files=options.import_file
            ):
                print("续页 RecallLeaf 已在后台运行，已为你呼出原有桌面窗口。")
                return 0
            err_code = getattr(exc, "winerror", None) or exc.errno
            print(
                f"端口 {options.port} 已被其他程序或另一个续页档案库占用（代码 {err_code}）。\n"
                "提示：请先检查系统托盘是否已有续页图标；如需并行打开另一个独立档案库，请使用 --port 8766。",
                file=sys.stderr,
            )
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
