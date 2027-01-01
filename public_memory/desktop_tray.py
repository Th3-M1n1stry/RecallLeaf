"""RecallLeaf lightweight system tray controller.

Provides:
- Zero-dependency native Windows system tray via Win32 `ctypes` (`Shell_NotifyIconW`).
- Optional `pystray` adapter for macOS/Linux desktop environments when installed.
- Deterministic `HeadlessTrayBackend` for automated verification & headless runs.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import sys
import threading
from typing import Callable


@dataclass(frozen=True)
class TrayAction:
    action_id: str
    label: str
    enabled: bool = True
    separator_before: bool = False


class TrayController:
    """Platform-independent tray menu state machine and command dispatcher."""

    def __init__(
        self,
        *,
        on_open_window: Callable[[], None],
        on_open_web: Callable[[], None],
        on_toggle_kill_switch: Callable[[], bool],
        on_create_snapshot: Callable[[], dict | None],
        on_open_data_folder: Callable[[], None],
        on_quit: Callable[[], None],
        status_provider: Callable[[], dict],
        icon_path: Path | None = None,
    ):
        self._on_open_window = on_open_window
        self._on_open_web = on_open_web
        self._on_toggle_kill_switch = on_toggle_kill_switch
        self._on_create_snapshot = on_create_snapshot
        self._on_open_data_folder = on_open_data_folder
        self._on_quit = on_quit
        self._status_provider = status_provider
        self.icon_path = icon_path
        self._backend = None
        self._running = False
        self._last_notice = ""

    @property
    def running(self) -> bool:
        return self._running

    @property
    def backend_name(self) -> str:
        if self._backend is None:
            return "none"
        return getattr(self._backend, "name", "unknown")

    @property
    def last_notice(self) -> str:
        return self._last_notice

    def status_summary(self) -> dict:
        try:
            data = self._status_provider() or {}
        except Exception:
            data = {}
        return {
            "records": int(data.get("records", 0) or 0),
            "grants": int(data.get("grants", 0) or 0),
            "agents": int(data.get("agents", 0) or 0),
            "paused": bool(data.get("paused", False)),
            "port": data.get("port"),
        }

    def tooltip_text(self) -> str:
        st = self.status_summary()
        state = "已紧急暂停外部访问" if st["paused"] else "本机运行中"
        return f"续页 RecallLeaf · {state}（记录 {st['records']} · 授权 {st['grants']}）"

    def build_menu(self) -> list[TrayAction]:
        st = self.status_summary()
        status_line = (
            f"状态：已暂停外部访问（记录 {st['records']} · 助手 {st['agents']}）"
            if st["paused"]
            else f"状态：运行中（记录 {st['records']} · 授权 {st['grants']}）"
        )
        kill_label = "恢复外部 AI 访问" if st["paused"] else "紧急暂停全部外部 AI 访问"
        return [
            TrayAction("open_window", "打开续页主窗口"),
            TrayAction("open_web", "在浏览器中打开轻量网页版"),
            TrayAction("status", status_line, enabled=False, separator_before=True),
            TrayAction("toggle_kill_switch", kill_label, separator_before=True),
            TrayAction("create_snapshot", "立即创建本机安全快照"),
            TrayAction("open_data_folder", "打开本机档案所在文件夹"),
            TrayAction("quit", "退出续页（安全停止服务）", separator_before=True),
        ]

    def dispatch(self, action_id: str) -> str:
        if action_id == "open_window":
            self._on_open_window()
            self._last_notice = "已呼出续页主窗口"
            return self._last_notice
        if action_id == "open_web":
            self._on_open_web()
            self._last_notice = "已在默认浏览器打开轻量网页版"
            return self._last_notice
        if action_id == "toggle_kill_switch":
            paused = bool(self._on_toggle_kill_switch())
            self._last_notice = "已紧急暂停全部外部 AI 访问" if paused else "已恢复外部 AI 按授权访问"
            return self._last_notice
        if action_id == "create_snapshot":
            snap = self._on_create_snapshot()
            snap_id = snap.get("id") if isinstance(snap, dict) else ""
            self._last_notice = f"已创建本机快照：{snap_id}" if snap_id else "已创建本机快照"
            return self._last_notice
        if action_id == "open_data_folder":
            self._on_open_data_folder()
            self._last_notice = "已打开本机档案目录"
            return self._last_notice
        if action_id == "quit":
            self._last_notice = "正在安全停止续页服务"
            self._on_quit()
            return self._last_notice
        return ""

    def start(self, *, headless: bool = False) -> bool:
        if self._running:
            return True
        if headless:
            self._backend = HeadlessTrayBackend(self)
            self._running = self._backend.start()
            return self._running
        if os.name == "nt":
            backend = WindowsWin32TrayBackend(self)
            if backend.start():
                self._backend = backend
                self._running = True
                return True
        pystray_backend = PystrayTrayBackend(self)
        if pystray_backend.start():
            self._backend = pystray_backend
            self._running = True
            return True
        self._backend = HeadlessTrayBackend(self)
        self._running = self._backend.start()
        return self._running

    def stop(self) -> None:
        if self._backend is not None:
            try:
                self._backend.stop()
            finally:
                self._backend = None
        self._running = False


class HeadlessTrayBackend:
    """In-memory tray backend for non-GUI environments and deterministic unit tests."""

    name = "headless"

    def __init__(self, controller: TrayController):
        self.controller = controller
        self.started = False

    def start(self) -> bool:
        self.started = True
        return True

    def stop(self) -> None:
        self.started = False


class PystrayTrayBackend:
    """Optional tray backend using `pystray` + Pillow if manually installed."""

    name = "pystray"

    def __init__(self, controller: TrayController):
        self.controller = controller
        self._icon = None

    def start(self) -> bool:
        if (
            os.name != "nt"
            and sys.platform != "darwin"
            and not os.environ.get("DISPLAY")
            and not os.environ.get("WAYLAND_DISPLAY")
        ):
            return False
        try:
            import io
            from PIL import Image
            import pystray
            from .desktop_icon import build_recallleaf_png
        except Exception:
            return False
        try:
            img = Image.open(io.BytesIO(build_recallleaf_png(32)))

            def _make_items():
                items = []
                for act in self.controller.build_menu():
                    if act.separator_before:
                        items.append(pystray.Menu.SEPARATOR)
                    if not act.enabled:
                        items.append(pystray.MenuItem(act.label, None, enabled=False))
                    else:
                        aid = act.action_id
                        items.append(
                            pystray.MenuItem(
                                act.label,
                                lambda _icon, _item, a=aid: self.controller.dispatch(a),
                                default=(aid == "open_window"),
                            )
                        )
                return items

            self._icon = pystray.Icon(
                "RecallLeaf",
                img,
                title=self.controller.tooltip_text(),
                menu=pystray.Menu(_make_items),
            )
            self._icon.run_detached()
            return True
        except Exception:
            self._icon = None
            return False

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None


class WindowsWin32TrayBackend:
    """Zero-dependency Windows native notification-area tray icon using Win32 ctypes."""

    name = "win32"

    def __init__(self, controller: TrayController):
        self.controller = controller
        self._thread: threading.Thread | None = None
        self._hwnd = None
        self._ready = threading.Event()
        self._started_ok = False

    def start(self) -> bool:
        if os.name != "nt":
            return False
        self._thread = threading.Thread(
            target=self._run_loop, name="recallleaf-win32-tray", daemon=True
        )
        self._thread.start()
        self._ready.wait(timeout=3.0)
        return self._started_ok

    def stop(self) -> None:
        if os.name != "nt" or not self._hwnd:
            return
        try:
            import ctypes

            WM_CLOSE = 0x0010
            from ctypes import wintypes
            post = ctypes.windll.user32.PostMessageW
            post.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            post.restype = wintypes.BOOL
            post(self._hwnd, WM_CLOSE, 0, 0)
        except Exception:
            pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            shell32 = ctypes.windll.shell32
            kernel32 = ctypes.windll.kernel32

            WM_DESTROY = 0x0002
            WM_CLOSE = 0x0010
            WM_USER = 0x0400
            WM_TRAYICON = WM_USER + 42
            WM_LBUTTONUP = 0x0202
            WM_LBUTTONDBLCLK = 0x0203
            WM_RBUTTONUP = 0x0205
            NIM_ADD = 0x00000000
            NIM_DELETE = 0x00000002
            NIF_MESSAGE = 0x00000001
            NIF_ICON = 0x00000002
            NIF_TIP = 0x00000004
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x00000010
            LR_DEFAULTSIZE = 0x00000040
            MF_STRING = 0x00000000
            MF_GRAYED = 0x00000001
            MF_SEPARATOR = 0x00000800
            TPM_LEFTALIGN = 0x0000
            TPM_BOTTOMALIGN = 0x0020
            TPM_RETURNCMD = 0x0100
            TPM_RIGHTBUTTON = 0x0002
            IDI_APPLICATION = 32512

            WNDPROCTYPE = ctypes.WINFUNCTYPE(
                ctypes.c_ssize_t,
                wintypes.HWND,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            )

            class WNDCLASSW(ctypes.Structure):
                _fields_ = [
                    ("style", wintypes.UINT),
                    ("lpfnWndProc", WNDPROCTYPE),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HICON),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                ]

            class NOTIFYICONDATAW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("hWnd", wintypes.HWND),
                    ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT),
                    ("hIcon", wintypes.HICON),
                    ("szTip", wintypes.WCHAR * 128),
                ]

            class POINT(ctypes.Structure):
                _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

            # ctypes defaults to a 32-bit int return value. Window, module,
            # icon and menu handles must retain pointer width on Win64.
            kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE
            user32.RegisterClassW.argtypes = (ctypes.POINTER(WNDCLASSW),)
            user32.RegisterClassW.restype = wintypes.ATOM
            user32.CreateWindowExW.argtypes = (
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
            )
            user32.CreateWindowExW.restype = wintypes.HWND
            user32.DefWindowProcW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            user32.DefWindowProcW.restype = ctypes.c_ssize_t
            user32.CreatePopupMenu.argtypes = ()
            user32.CreatePopupMenu.restype = wintypes.HMENU
            user32.AppendMenuW.argtypes = (wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR)
            user32.AppendMenuW.restype = wintypes.BOOL
            user32.TrackPopupMenuEx.argtypes = (wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p)
            user32.TrackPopupMenuEx.restype = wintypes.UINT
            user32.GetCursorPos.argtypes = (ctypes.POINTER(POINT),)
            user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
            user32.DestroyMenu.argtypes = (wintypes.HMENU,)
            user32.DestroyWindow.argtypes = (wintypes.HWND,)
            user32.LoadImageW.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT)
            user32.LoadImageW.restype = wintypes.HANDLE
            # LoadIcon accepts string IDs or integer resource IDs encoded as pointers.
            user32.LoadIconW.argtypes = (wintypes.HINSTANCE, ctypes.c_void_p)
            user32.LoadIconW.restype = wintypes.HICON
            user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
            user32.TranslateMessage.argtypes = (ctypes.POINTER(wintypes.MSG),)
            user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
            user32.DispatchMessageW.restype = ctypes.c_ssize_t
            user32.UnregisterClassW.argtypes = (wintypes.LPCWSTR, wintypes.HINSTANCE)
            shell32.Shell_NotifyIconW.argtypes = (wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW))
            shell32.Shell_NotifyIconW.restype = wintypes.BOOL

            hinstance = kernel32.GetModuleHandleW(None)
            class_name = f"RecallLeafTrayWindow_{os.getpid()}_{id(self)}"

            def _show_context_menu(hwnd):
                hmenu = user32.CreatePopupMenu()
                if not hmenu:
                    return
                id_map = {}
                try:
                    actions = self.controller.build_menu()
                    cmd_id = 1001
                    for act in actions:
                        if act.separator_before:
                            user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                        flags = MF_STRING if act.enabled else (MF_STRING | MF_GRAYED)
                        user32.AppendMenuW(hmenu, flags, cmd_id, act.label)
                        id_map[cmd_id] = act.action_id
                        cmd_id += 1
                    pt = POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    user32.SetForegroundWindow(hwnd)
                    chosen = user32.TrackPopupMenuEx(
                        hmenu,
                        TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RETURNCMD | TPM_RIGHTBUTTON,
                        pt.x,
                        pt.y,
                        hwnd,
                        None,
                    )
                    if chosen and chosen in id_map:
                        self.controller.dispatch(id_map[chosen])
                finally:
                    user32.DestroyMenu(hmenu)

            def _wnd_proc(hwnd, msg, wparam, lparam):
                if msg == WM_TRAYICON:
                    evt = lparam & 0xFFFF
                    if evt in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                        self.controller.dispatch("open_window")
                        return 0
                    if evt == WM_RBUTTONUP:
                        _show_context_menu(hwnd)
                        return 0
                elif msg == WM_CLOSE:
                    user32.DestroyWindow(hwnd)
                    return 0
                elif msg == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            wnd_proc_ref = WNDPROCTYPE(_wnd_proc)
            wc = WNDCLASSW()
            wc.lpfnWndProc = wnd_proc_ref
            wc.hInstance = hinstance
            wc.lpszClassName = class_name
            user32.RegisterClassW(ctypes.byref(wc))

            hwnd = user32.CreateWindowExW(
                0, class_name, "RecallLeaf Tray", 0, 0, 0, 0, 0, None, None, hinstance, None
            )
            if not hwnd:
                self._ready.set()
                return
            self._hwnd = hwnd

            hicon = None
            if self.controller.icon_path and self.controller.icon_path.is_file():
                hicon = user32.LoadImageW(
                    None,
                    str(self.controller.icon_path),
                    IMAGE_ICON,
                    32,
                    32,
                    LR_LOADFROMFILE | LR_DEFAULTSIZE,
                )
            if not hicon:
                hicon = user32.LoadIconW(None, IDI_APPLICATION)

            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = hwnd
            nid.uID = 1
            nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = WM_TRAYICON
            nid.hIcon = hicon
            nid.szTip = self.controller.tooltip_text()[:127]

            if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
                user32.DestroyWindow(hwnd)
                self._hwnd = None
                self._ready.set()
                return

            self._started_ok = True
            self._ready.set()
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
            user32.UnregisterClassW(class_name, hinstance)
            self._hwnd = None
        except Exception:
            self._hwnd = None
            self._ready.set()
