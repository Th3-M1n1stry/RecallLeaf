"""RecallLeaf 0.6.1 Polish Regression Suite.

Covers all targeted 0.6.1 fixes from independent Windows/Edge real-machine acceptance:
1. Strict CSP preserved (`style-src 'self'`, zero `'unsafe-inline'`) with 0 static inline
   `style="..."` in `index.html` and 0 dynamic `.style.*` mutations in `app.js` / `brand.js`,
   plus custom backdrop PNG render/clear CSS contract.
2. Archive cards (`#recordList article`) and home cards always display the actual original
   attachment filename (`original.dat`, `sample.md`) even when a body/summary is present,
   and `browser-check.cjs` enforces zero CSP violations + `.file-row-file` + custom backdrop.
3. Race-free HTTP server & `DesktopAppSession` shutdown (`_serving_active` / `_serving_done`
   + `start_http_thread()`) eliminating teardown `WinError 10038` both for managed threads
   and direct `server.serve_forever()` threads without deadlocking pre-serve `stop()`.
4. UTF-8 CLI stdout/stderr reconfiguration without requiring `PYTHONUTF8=1` (safe under
   non-UTF-8 locales and in-process `io.StringIO` redirection).
"""
from __future__ import annotations

import base64
from contextlib import redirect_stderr, redirect_stdout
import http.client
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import public_memory
import recallleaf
from public_memory import desktop, server, snapshot


def _make_tiny_png(width: int = 8, height: int = 6, rgb: tuple[int, int, int] = (31, 78, 61)) -> bytes:
    """Build a valid minimal RGB PNG purely with stdlib zlib/struct (no large base64 blobs)."""
    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    row = b"\x00" + bytes(rgb) * width
    raw = row * height
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )


def _http_raw(port: int, method: str, path: str, body: dict | None = None, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        hdrs = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, raw
    finally:
        conn.close()


class TestRecallLeaf061StrictCSPAndFilenameContract(unittest.TestCase):
    def test_zero_inline_or_dynamic_styles_and_strict_csp_intact(self):
        ui_dir = REPO_ROOT / "public_memory" / "ui"
        html = (ui_dir / "index.html").read_text("utf-8")
        css = (ui_dir / "style.css").read_text("utf-8")
        app_js = (ui_dir / "app.js").read_text("utf-8")
        brand_js = (ui_dir / "brand.js").read_text("utf-8")

        # 1. Zero static inline style attributes or <style> tags in index.html
        self.assertIsNone(
            re.search(r"\bstyle\s*=", html, re.I),
            "index.html must not contain static inline style=... attributes under style-src 'self'",
        )
        self.assertIsNone(
            re.search(r"<\s*style\b", html, re.I),
            "index.html must not contain inline <style> blocks under style-src 'self'",
        )

        # 2. Zero dynamic .style.* / .style[...] / setAttribute('style', ...) in app.js & brand.js
        for fname, src in (("app.js", app_js), ("brand.js", brand_js)):
            self.assertIsNone(
                re.search(r"\.style\s*(?:\.|\[)", src),
                f"{fname} must not mutate element.style directly under style-src 'self'",
            )
            self.assertIsNone(
                re.search(r"""setAttribute\s*\(\s*["']style["']""", src, re.I),
                f"{fname} must not call setAttribute('style', ...) under style-src 'self'",
            )
            self.assertIsNone(
                re.search(r"""\bstyle\s*=\s*["']""", src, re.I),
                f"{fname} must not inject inline style= strings under style-src 'self'",
            )

        # 3. External stylesheet defines all replacement utility & custom-backdrop contrast rules
        for selector in (
            ".hero.has-custom-backdrop",
            ".file-row-file",
            ".bm-open",
            ".actions-start",
            ".push-left",
            ".empty-plain",
        ):
            self.assertIn(selector, css, f"Missing CSS rule {selector} in style.css")

        # 4. Live HTTP server preserves strict CSP without 'unsafe-inline'
        with tempfile.TemporaryDirectory(prefix="rl061-csp-") as tmp:
            srv = server.MemoryHTTPServer(Path(tmp) / "memory.sqlite3", port=0)
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            srv._serving_started.wait(timeout=2.0)
            try:
                for path in ("/", "/style.css", "/app.js", "/brand.js"):
                    status, hdrs, _ = _http_raw(srv.server_port, "GET", path)
                    self.assertEqual(status, 200, path)
                    csp = hdrs.get("content-security-policy", "")
                    self.assertIn("style-src 'self'", csp)
                    self.assertIn("script-src 'self'", csp)
                    self.assertIn("img-src 'self' blob: data:", csp)
                    self.assertNotIn("unsafe-inline", csp)
                    self.assertNotIn("unsafe-eval", csp)

                # Upload & fetch custom PNG backdrop while keeping strict CSP intact
                owner_hdr = {"X-Owner-Token": srv.owner_token}
                png = _make_tiny_png()
                st_up, _, raw_up = _http_raw(
                    srv.server_port,
                    "POST",
                    "/owner/ui/backdrop",
                    {"filename": "forest-canvas.png", "data_b64": base64.b64encode(png).decode("ascii")},
                    headers=owner_hdr,
                )
                self.assertEqual(st_up, 200, raw_up)
                st_get, hdr_get, raw_get = _http_raw(
                    srv.server_port, "GET", "/owner/ui/backdrop", headers=owner_hdr
                )
                self.assertEqual(st_get, 200)
                self.assertEqual(hdr_get.get("content-type"), "image/png")
                self.assertEqual(raw_get, png)
                self.assertIn("style-src 'self'", hdr_get.get("content-security-policy", ""))
                st_del, _, _ = _http_raw(
                    srv.server_port, "POST", "/owner/ui/backdrop/clear", {}, headers=owner_hdr
                )
                self.assertEqual(st_del, 200)
            finally:
                srv.shutdown()
                thread.join(timeout=3.0)
                srv.server_close()

    def test_archive_card_always_renders_real_attachment_filename_and_browser_check_hooks(self):
        ui_dir = REPO_ROOT / "public_memory" / "ui"
        app_js = (ui_dir / "app.js").read_text("utf-8")
        check_js = (ui_dir / "browser-check.cjs").read_text("utf-8")

        # libraryRowNode must render `.file-row-file` unconditionally when `record.attachment` exists
        m = re.search(r"function libraryRowNode\([^)]*\)\s*\{(.*?)\n\s*function ", app_js, re.S)
        self.assertIsNotNone(m, "libraryRowNode not found in app.js")
        fn_body = m.group(1)
        self.assertIn("file-row-file", fn_body)
        self.assertIn("record.attachment.filename", fn_body)
        self.assertNotIn("}else if(record.attachment)", fn_body)

        # browser-check.cjs enforces zero CSP violations (console + DOM securitypolicyviolation),
        # explicit attachment filename assertions, and custom backdrop upload/render/clear
        self.assertIn("securitypolicyviolation", check_js)
        self.assertIn("__rlCspViolations", check_js)
        self.assertIn("assert.deepEqual(domCsp,[])", check_js)
        self.assertIn(".file-row-file", check_js)
        self.assertIn("original.dat", check_js)
        self.assertIn("sample.md", check_js)
        self.assertIn("heroCustomImg", check_js)
        self.assertIn("cedar-sky.png", check_js)


class TestRecallLeaf061ShutdownLifecycleAndUTF8CLI(unittest.TestCase):
    def test_desktop_session_stop_cleanly_shuts_down_direct_and_managed_serve_forever(self):
        # Record any uncaught exceptions raised in daemon threads (such as WinError 10038 on Windows)
        thread_errors: list[BaseException] = []
        prev_hook = threading.excepthook

        def _capture_hook(args):
            thread_errors.append(args.exc_value)

        threading.excepthook = _capture_hook
        try:
            with tempfile.TemporaryDirectory(prefix="rl061-life-") as tmp:
                # Case A: Direct server.serve_forever() bypassing DesktopAppSession._serve_http_forever
                sess_direct = desktop.DesktopAppSession(
                    Path(tmp) / "direct.sqlite3",
                    port=0,
                    window_mode="headless",
                    headless_tray=True,
                )
                sess_direct.start_core()
                srv_direct = sess_direct.server
                assert srv_direct is not None
                t_direct = threading.Thread(target=srv_direct.serve_forever, daemon=True)
                t_direct.start()
                self.assertTrue(srv_direct._serving_started.wait(timeout=2.0))
                self.assertTrue(srv_direct._serving_active)
                st, _, _ = _http_raw(
                    srv_direct.server_port,
                    "GET",
                    "/owner/state",
                    headers={"X-Owner-Token": srv_direct.owner_token},
                )
                self.assertEqual(st, 200)
                sess_direct.stop()
                t_direct.join(timeout=3.0)
                self.assertFalse(t_direct.is_alive())
                self.assertFalse(srv_direct._serving_active)
                self.assertTrue(srv_direct._serving_done.is_set())

                # Case B: Managed start_http_thread()
                sess_managed = desktop.DesktopAppSession(
                    Path(tmp) / "managed.sqlite3",
                    port=0,
                    window_mode="headless",
                    headless_tray=True,
                )
                sess_managed.start_core()
                srv_managed = sess_managed.server
                assert srv_managed is not None
                t_managed = sess_managed.start_http_thread()
                self.assertTrue(sess_managed._serving)
                self.assertTrue(srv_managed._serving_active)
                st2, _, _ = _http_raw(
                    srv_managed.server_port,
                    "GET",
                    "/owner/state",
                    headers={"X-Owner-Token": srv_managed.owner_token},
                )
                self.assertEqual(st2, 200)
                sess_managed.stop()
                self.assertFalse(t_managed.is_alive())
                self.assertFalse(sess_managed._serving)
                self.assertTrue(srv_managed._serving_done.is_set())

                # Case C: stop() called BEFORE serve_forever() never deadlocks
                sess_idle = desktop.DesktopAppSession(
                    Path(tmp) / "idle.sqlite3",
                    port=0,
                    window_mode="headless",
                    headless_tray=True,
                )
                sess_idle.start_core()
                t0 = time.monotonic()
                sess_idle.stop()
                elapsed = time.monotonic() - t0
                self.assertLess(elapsed, 2.0, "stop() without serve_forever() must not deadlock")
        finally:
            threading.excepthook = prev_hook

        self.assertEqual(thread_errors, [], f"Unexpected daemon thread exceptions: {thread_errors}")

    def test_snapshot_cli_emits_valid_utf8_without_pythonutf8_and_handles_stringio(self):
        with tempfile.TemporaryDirectory(prefix="rl061-utf8-") as tmp:
            db_path = Path(tmp) / "archive.sqlite3"
            srv = server.MemoryHTTPServer(db_path, port=0)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            srv._serving_started.wait(timeout=2.0)
            try:
                env = dict(os.environ)
                env.pop("PYTHONUTF8", None)
                env.pop("PYTHONIOENCODING", None)
                env["PYTHONDONTWRITEBYTECODE"] = "1"
                if os.name != "nt":
                    env["LC_ALL"] = "C"
                    env["LANG"] = "C"

                # 1. Restore while DB locked emits UTF-8 Chinese stderr
                p_busy = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "recallleaf.snapshot",
                        "restore",
                        "nonexistent-snap-061",
                        "--data",
                        str(db_path),
                        "--yes",
                    ],
                    cwd=str(REPO_ROOT),
                    env=env,
                    capture_output=True,
                    timeout=15,
                )
                self.assertEqual(p_busy.returncode, 1)
                err_txt = p_busy.stderr.decode("utf-8", errors="strict")
                self.assertIn("无法恢复", err_txt)

                # 2. Restore without --yes emits UTF-8 Chinese reminder
                p_noyes = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "recallleaf.snapshot",
                        "restore",
                        "nonexistent-snap-061",
                        "--data",
                        str(db_path),
                    ],
                    cwd=str(REPO_ROOT),
                    env=env,
                    capture_output=True,
                    timeout=15,
                )
                self.assertEqual(p_noyes.returncode, 2)
                err_noyes = p_noyes.stderr.decode("utf-8", errors="strict")
                self.assertIn("请先停止", err_noyes)

                # 3. Verify emits pure UTF-8 JSON stdout
                p_ver = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "recallleaf.snapshot",
                        "verify",
                        "nonexistent-snap-061",
                        "--data",
                        str(db_path),
                    ],
                    cwd=str(REPO_ROOT),
                    env=env,
                    capture_output=True,
                    timeout=15,
                )
                self.assertEqual(p_ver.returncode, 1)
                parsed = json.loads(p_ver.stdout.decode("utf-8", errors="strict"))
                self.assertIs(parsed.get("ok"), False)
            finally:
                srv.shutdown()
                t.join(timeout=3.0)
                srv.server_close()

            # 4. In-process StringIO redirection works cleanly without reconfigure AttributeError
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                rc = snapshot.main(["list", "--data", str(db_path)])
            self.assertEqual(rc, 0)
            self.assertIn("snapshots", json.loads(out_buf.getvalue()))

    def test_061_version_alignment(self):
        self.assertEqual(public_memory.__version__, "0.6.1")
        self.assertEqual(recallleaf.__version__, "0.6.1")
        self.assertIn('version = "0.6.1"', (REPO_ROOT / "pyproject.toml").read_text("utf-8"))
        self.assertIn("0.6.1", (REPO_ROOT / "Run-RecallLeaf.py").read_text("utf-8"))
        self.assertIn("0.6.1", (REPO_ROOT / "Start-RecallLeaf-Desktop.cmd").read_text("utf-8"))
        self.assertIn("0.6.1", (REPO_ROOT / "Start-RecallLeaf-Web.cmd").read_text("utf-8"))
        self.assertIn("0.6.1", (REPO_ROOT / "windows_help" / "welcome.txt").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
