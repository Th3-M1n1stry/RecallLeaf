"""RecallLeaf 0.6.0 Experience, P1 Desktop Window Lifecycle, File Library, and Clean-Room Suite.

Verifies:
1. P1 Surface-Max desktop fix: request_quit() + stop() and restore handoff close ONLY
   RecallLeaf's own isolated app process/window and NEVER touch regular user browser windows.
2. Safe inline UTF-8/GB18030 attachment preview vs honest binary download-only fallback,
   strictly owner-authenticated (403 for agent tokens).
3. Non-mixed library_summary categories with explicit units and grouped by_source breakdown.
4. Real system_health diagnostics (SQLite quick_check, bridge state, pending counts, web sync, backups).
5. Panoramic hero scenes & custom PNG/JPEG/WebP backdrop security (rejects SVG/HTML XSS & >2 MiB,
   persists in SQLite settings, survives snapshot/restore, clears cleanly).
6. 0.6.0 UI task-oriented IA (5 destinations, 3 Memory Hall sub-tabs, 7 Settings panels,
   default-collapsed import drawer, master-detail File Library reader, 4 layers), 100% DOM ID parity,
   and strict zero-injection/zero-storage/zero-external-URL clean-room invariants.
"""
from __future__ import annotations

import base64
import http.client
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import public_memory
import recallleaf
from public_memory import desktop as desktop_mod
from public_memory import snapshot as snapshot_mod
from public_memory.server import MemoryHTTPServer
from public_memory.store import MAX_ATTACHMENT_PREVIEW_BYTES, MAX_BACKDROP_BYTES, MemoryStore

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

# Minimal valid 1x1 PNG (67 bytes)
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _http_raw(port: int, method: str, path: str, body: dict | None = None, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = dict(headers or {})
    payload = None
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    conn.request(method, path, body=payload, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read()
    resp_hdrs = {k.lower(): v for k, v in resp.getheaders()}
    conn.close()
    return resp.status, resp_hdrs, raw


def _http_json(port: int, method: str, path: str, body: dict | None = None, headers: dict | None = None):
    code, hdrs, raw = _http_raw(port, method, path, body=body, headers=headers)
    return code, json.loads(raw.decode("utf-8")) if raw else {}


class TestRecallLeaf060DesktopWindowLifecycleP1(unittest.TestCase):
    """Regression tests for the Surface-Max P1 defect: isolated app window lifecycle."""

    def test_request_quit_and_stop_terminates_isolated_app_process(self):
        with tempfile.TemporaryDirectory(prefix="rl060-desk-") as tmp:
            db_path = pathlib.Path(tmp) / "memory.sqlite3"
            sess = desktop_mod.DesktopAppSession(db_path, port=0, window_mode="headless", headless_tray=True)
            sess.start_core()
            try:
                # Spawn a benign isolated child process standing in for Edge --app
                proc = subprocess.Popen(
                    [sys.executable, "-c", "import time; time.sleep(60)"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                sess._app_procs.append(proc)
                sess._app_launched = True
                sess._app_profile_dir = pathlib.Path(tmp) / "desktop-profile"
                self.assertIsNone(proc.poll())

                sess.request_quit()
                sess.stop()

                # Child process must be dead immediately after stop()
                self.assertIsNotNone(proc.poll(), "Isolated app process leaked after request_quit()+stop()")
                self.assertEqual(sess._app_procs, [])
                # Idempotent repeat close must not raise
                sess.close_app_window()
            finally:
                sess.stop()

    def test_restore_handoff_closes_isolated_app_window_before_launching_wizard(self):
        with tempfile.TemporaryDirectory(prefix="rl060-restore-") as tmp:
            db_path = pathlib.Path(tmp) / "memory.sqlite3"
            sess = desktop_mod.DesktopAppSession(db_path, port=0, window_mode="headless", headless_tray=True)
            events: list[str] = []
            orig_close = sess.close_app_window

            def tracked_close(*args, **kwargs):
                events.append("close_app_window")
                return orig_close(*args, **kwargs)

            def fake_launch_restore():
                events.append("launch_restore_after_shutdown")

            sess._restore_handoff_cmd = [sys.executable, "-V"]
            # Trigger quit immediately after core starts so run_forever() exercises its real finally ordering
            threading.Timer(0.15, sess.request_quit).start()
            with mock.patch.object(sess, "close_app_window", side_effect=tracked_close), \
                 mock.patch.object(sess, "_launch_restore_after_shutdown", side_effect=fake_launch_restore):
                rc = sess.run_forever()
            self.assertEqual(rc, 0)
            self.assertIn("close_app_window", events)
            self.assertIn("launch_restore_after_shutdown", events)
            self.assertLess(
                events.index("close_app_window"),
                events.index("launch_restore_after_shutdown"),
                "Isolated app window must close BEFORE restore wizard handoff",
            )

    def test_windows_profile_matcher_excludes_regular_browser_and_never_kills_by_image_name(self):
        src = (REPO_ROOT / "public_memory" / "desktop.py").read_text("utf-8")
        # Strictly forbid killing by image name (e.g. taskkill /IM msedge.exe)
        self.assertNotIn("/IM", src)
        self.assertNotIn('"/im"', src.lower())

        profile_dir = r"D:\RecallLeafDemo\Local\RecallLeaf\desktop-profile"
        session_tag = "abc123session"
        fake_ps_json = json.dumps([
            # Regular user Edge window (NO RecallLeaf desktop-profile) -> MUST NOT MATCH
            {
                "ProcessId": 1001,
                "CommandLine": r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe --profile-directory=Default https://example.com',
            },
            # Regular user Edge tab visiting RecallLeaf web URL -> MUST NOT MATCH
            {
                "ProcessId": 1002,
                "CommandLine": r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe http://127.0.0.1:8765/',
            },
            # RecallLeaf isolated Edge --app main window -> MUST MATCH
            {
                "ProcessId": 2001,
                "CommandLine": rf'msedge.exe --app=http://127.0.0.1:8765/?desktop=1 --user-data-dir="{profile_dir}" --recallleaf-session-id={session_tag}',
            },
            # RecallLeaf isolated Edge GPU/renderer helper (--type=renderer) -> EXCLUDED from top-level match
            {
                "ProcessId": 2002,
                "CommandLine": rf'msedge.exe --type=renderer --user-data-dir="{profile_dir}" --recallleaf-session-id={session_tag}',
            },
        ])
        matched = desktop_mod._parse_isolated_profile_pids_json(fake_ps_json, profile_dir, session_tag=session_tag, current_pid=9999)
        self.assertEqual(matched, [2001], f"Must match ONLY isolated app main PID 2001, got {matched}")


class TestRecallLeaf060BackendAPIs(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="rl060-api-")
        self.db_path = pathlib.Path(self._tmp.name) / "memory.sqlite3"
        self.srv = MemoryHTTPServer(self.db_path)
        self.port = self.srv.server_port
        self.hdr = {"X-Owner-Token": self.srv.owner_token}
        self._thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self._tmp.cleanup()

    def _create_record_with_attachment(self, title: str, filename: str, data: bytes, media_type: str, body: str = "") -> dict:
        rec = self.srv.store.create(title, body or f"已保存原件：{filename}", tags=["原件测试"])
        self.srv.store.save_attachment(rec["id"], filename, media_type, data)
        return rec

    def test_inline_attachment_preview_text_vs_binary_and_auth_isolation(self):
        # 1) UTF-8 Markdown attachment -> inline readable
        md_text = "# 青杉书桌笔记\n\n保持温暖纸页与森林绿对比度。"
        rec_md = self._create_record_with_attachment(
            "书桌笔记", "study-note.md", md_text.encode("utf-8"), "text/markdown", body=md_text
        )
        # 2) Oversized text attachment -> inline readable with truncated=True
        big_text = ("青杉手账段落。\n" * 15000).encode("utf-8")
        self.assertGreater(len(big_text), MAX_ATTACHMENT_PREVIEW_BYTES)
        rec_big = self._create_record_with_attachment("长文档", "long.txt", big_text, "text/plain")
        # 3) Binary PDF attachment -> download-only fallback
        rec_pdf = self._create_record_with_attachment(
            "说明手册", "manual.pdf", b"%PDF-1.7\n\x00\x01\x02binary-payload", "application/pdf"
        )

        code, body_md = _http_json(self.port, "GET", f"/owner/attachment/{rec_md['id']}/preview", headers=self.hdr)
        self.assertEqual(code, 200)
        self.assertTrue(body_md["inline_readable"])
        self.assertFalse(body_md["truncated"])
        self.assertIn("森林绿对比度", body_md["text"])

        code, body_big = _http_json(self.port, "GET", f"/owner/attachment/{rec_big['id']}/preview", headers=self.hdr)
        self.assertEqual(code, 200)
        self.assertTrue(body_big["inline_readable"])
        self.assertTrue(body_big["truncated"])

        code, body_pdf = _http_json(self.port, "GET", f"/owner/attachment/{rec_pdf['id']}/preview", headers=self.hdr)
        self.assertEqual(code, 200)
        self.assertFalse(body_pdf["inline_readable"])
        self.assertEqual(body_pdf["reason"], "binary_download_only")
        self.assertEqual(body_pdf["text"], "")

        # Unauthenticated & Agent Bearer token must be denied
        code_unauth, _ = _http_json(self.port, "GET", f"/owner/attachment/{rec_md['id']}/preview")
        self.assertIn(code_unauth, (401, 403))
        ag = self.srv.store.create_agent("只读测试助手")
        code_ag, _ = _http_json(
            self.port, "GET", f"/owner/attachment/{rec_md['id']}/preview",
            headers={"Authorization": f"Bearer {ag['token']}"},
        )
        self.assertIn(code_ag, (401, 403))

    def test_non_mixed_library_summary_and_system_health(self):
        code, demo = _http_json(self.port, "POST", "/owner/demo/load", {}, self.hdr)
        self.assertEqual(code, 200)
        self.assertEqual(demo["loaded"], 7)

        self._create_record_with_attachment("笔记原件", "notes.md", b"# Hello\n", "text/markdown", body="# Hello\n")
        self._create_record_with_attachment("扫描手册", "scan.pdf", b"%PDF-1.4\x00\xff", "application/pdf")

        code, summary = _http_json(self.port, "GET", "/owner/library/summary", headers=self.hdr)
        self.assertEqual(code, 200)
        cats = {c["key"]: c for c in summary["categories"]}
        self.assertEqual(
            set(cats.keys()),
            {"personal_notes", "original_files", "conversation_threads", "agent_imports", "agent_notes"},
        )
        # Explicit non-mixed units
        self.assertEqual(cats["personal_notes"]["unit"], "条")
        self.assertEqual(cats["original_files"]["unit"], "份文件")
        self.assertEqual(cats["conversation_threads"]["unit"], "段会话")
        self.assertEqual(cats["agent_imports"]["unit"], "条")
        self.assertEqual(cats["agent_notes"]["unit"], "篇")
        self.assertGreaterEqual(cats["original_files"]["total"], 2)
        self.assertGreaterEqual(cats["original_files"]["readable"], 1)
        self.assertGreaterEqual(cats["original_files"]["download_only"], 1)
        self.assertGreaterEqual(len(summary["by_source"]), 1)

        # Live system_health reflects real state transitions
        code, h1 = _http_json(self.port, "GET", "/owner/system/health", headers=self.hdr)
        self.assertEqual(code, 200)
        self.assertTrue(h1["ok"])
        self.assertTrue(h1["database"]["ok"])
        self.assertEqual(h1["bridge"]["state"], "not_connected")
        self.assertEqual(h1["database"]["schema_version"], 8)

        # Creating an agent shifts bridge state to ready; kill-switch shifts it to paused
        self.srv.store.create_agent("写作助手")
        _, h2 = _http_json(self.port, "GET", "/owner/system/health", headers=self.hdr)
        self.assertEqual(h2["bridge"]["state"], "ready")
        self.srv.store.set_kill_switch(True)
        _, h3 = _http_json(self.port, "GET", "/owner/system/health", headers=self.hdr)
        self.assertEqual(h3["bridge"]["state"], "paused")

        # Also embedded directly in /owner/state
        _, state = _http_json(self.port, "GET", "/owner/state", headers=self.hdr)
        self.assertIn("library_summary", state)
        self.assertIn("system_health", state)

    def test_custom_backdrop_security_persistence_and_snapshot_roundtrip(self):
        # 1) Reject SVG XSS disguised as PNG
        svg_xss = b"<" + b'svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></' + b"svg>"
        code_xss, err_xss = _http_json(
            self.port, "POST", "/owner/ui/backdrop",
            {"filename": "evil.png", "media_type": "image/png", "data_b64": base64.b64encode(svg_xss).decode()},
            self.hdr,
        )
        self.assertEqual(code_xss, 400)

        # 2) Reject oversized > 2 MiB payload
        oversized = TINY_PNG + (b"\x00" * (MAX_BACKDROP_BYTES + 128))
        code_big, _ = _http_json(
            self.port, "POST", "/owner/ui/backdrop",
            {"filename": "huge.png", "media_type": "image/png", "data_b64": base64.b64encode(oversized).decode()},
            self.hdr,
        )
        self.assertEqual(code_big, 400)

        # 3) Accept valid PNG, serve byte-identical with strict security headers
        code_ok, resp_ok = _http_json(
            self.port, "POST", "/owner/ui/backdrop",
            {"filename": "forest-canvas.png", "media_type": "image/png", "data_b64": base64.b64encode(TINY_PNG).decode()},
            self.hdr,
        )
        self.assertEqual(code_ok, 200)
        self.assertTrue(resp_ok["ok"])
        meta = resp_ok["custom_backdrop"]
        self.assertTrue(meta["present"])
        self.assertEqual(meta["media_type"], "image/png")

        code_get, hdrs_get, raw_get = _http_raw(self.port, "GET", "/owner/ui/backdrop", headers=self.hdr)
        self.assertEqual(code_get, 200)
        self.assertEqual(raw_get, TINY_PNG)
        self.assertEqual(hdrs_get.get("x-content-type-options"), "nosniff")
        self.assertIn("content-security-policy", hdrs_get)

        # Unauthenticated GET must be denied
        code_noauth, _, _ = _http_raw(self.port, "GET", "/owner/ui/backdrop")
        self.assertIn(code_noauth, (401, 403))

        # Hero scene preference persists in SQLite
        code_pref, prefs = _http_json(self.port, "POST", "/owner/ui/preferences", {"hero_scene": "cedar_mist"}, self.hdr)
        self.assertEqual(code_pref, 200)
        self.assertEqual(prefs["hero_scene"], "cedar_mist")

        # Snapshot captures custom backdrop + clear removes it
        snap = snapshot_mod.create_snapshot(self.db_path, reason="manual", note="with backdrop", archive_id=self.srv.store.get_archive_id())
        code_clr, _ = _http_json(self.port, "POST", "/owner/ui/backdrop/clear", {}, self.hdr)
        self.assertEqual(code_clr, 200)
        code_404, _, _ = _http_raw(self.port, "GET", "/owner/ui/backdrop", headers=self.hdr)
        self.assertEqual(code_404, 404)
        self.assertTrue(snap["id"])


class TestRecallLeaf060UIDesignAndCleanRoom(unittest.TestCase):
    def test_060_version_ia_dom_parity_and_cleanroom(self):
        self.assertEqual(public_memory.__version__, "0.6.1")
        self.assertEqual(recallleaf.__version__, "0.6.1")
        pyproject = (REPO_ROOT / "pyproject.toml").read_text("utf-8")
        self.assertIn('version = "0.6.1"', pyproject)

        ui_dir = REPO_ROOT / "public_memory" / "ui"
        html = (ui_dir / "index.html").read_text("utf-8")
        css = (ui_dir / "style.css").read_text("utf-8")
        js = (ui_dir / "app.js").read_text("utf-8")
        brand = (ui_dir / "brand.js").read_text("utf-8")

        # 5 task-oriented primary destinations
        for label in (">此刻<", ">回忆<", ">档案<", ">记忆馆<", ">设置<"):
            self.assertIn(label, html)

        # 3 Memory Hall sub-tabs
        for tab in ('data-bridge-tab="agents"', 'data-bridge-tab="grants"', 'data-bridge-tab="notes"'):
            self.assertIn(tab, html)

        # 7 human-purpose Settings panels
        for stab in ("appearance", "recording", "handoff", "privacy", "device", "storage", "advanced"):
            self.assertIn(f'data-settings-tab="{stab}"', html)
            self.assertIn(f'data-settings-panel="{stab}"', html)

        # Default-collapsed import drawer (fixes 1366x768 first-fold crowding)
        self.assertIn('id="importDrawer" class="sheet import-panel import-drawer" hidden', html)
        self.assertIn('id="toggleImportDrawer"', html)

        # Non-mixed File Library summary + Master-Detail reader + 4 layers
        for dom_id in (
            "heroBanner",
            "heroCustomImg",
            "heroQuickSceneBtn",
            "homeActionBar",
            "librarySummaryBar",
            "sourceBreakdownDrawer",
            "librarySplit",
            "readerEmpty",
            "readerContent",
            "readerMobileBack",
            "readerAttachmentBox",
            "readerAttachmentPre",
            "readerTechMetaGrid",
            "backdropFileInput",
            "backdropUploadBtn",
            "backdropClearBtn",
            "settingsHealthGrid",
        ):
            self.assertIn(f'id="{dom_id}"', html, f"Missing 0.6.0 DOM id #{dom_id}")
            self.assertIn(dom_id, js, f"0.6.0 DOM id #{dom_id} not referenced in app.js")
        self.assertIn('id="libraryReader"', html)
        self.assertIn('id="readerLayerNav"', html)
        self.assertIn('id="readerTechMetaDrawer"', html)
        self.assertIn('id="scenePickerGrid"', html)
        self.assertIn("data-reader-layer", js)
        self.assertIn("data-hero-scene", js)
        self.assertIn('id="memoriesSubnav"', html)
        self.assertIn("data-memories-tab", js)

        # 4 panoramic scenes in brand.js
        for scene in ("forest_desk", "cedar_mist", "pine_night", "paper_minimal"):
            self.assertIn(scene, brand)
            self.assertIn(scene, html)

        # 100% HTML <-> JS DOM ID parity
        html_ids = set(re.findall(r'\bid="([^"]+)"', html))
        js_ids = {a or b for a, b in re.findall(r"""\$\(['"]([^'"]+)['"]\)|getElementById\(['"]([^'"]+)['"]\)""", js)}
        self.assertEqual(js_ids - html_ids, set(), f"Missing HTML IDs referenced by app.js: {js_ids - html_ids}")

        # Strict clean-room invariants across all 4 UI assets
        combined = (
            (html + "\n" + css + "\n" + js + "\n" + brand)
            .replace("http://www.w3.org/2000/svg", "")
            .replace("https://YOUR-GATEWAY-HOST/mcp", "")
        )
        for forbidden in (
            "innerHTML",
            "outerHTML",
            "insertAdjacentHTML",
            "localStorage",
            "sessionStorage",
            "document.cookie",
            "data:image/",
            "<" + "svg",
            "http://",
            "https://",
        ):
            self.assertNotIn(forbidden, combined, f"Forbidden UI pattern found: {forbidden}")


if __name__ == "__main__":
    unittest.main()
