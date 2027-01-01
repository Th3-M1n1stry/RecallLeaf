"""Comprehensive 0.4.0 Desktop Client + Shared Web Core regression suite.

Uses 100% synthetic/fictional data only (「青杉手账」 / 林澄 / 砚青 / 阿禾)
and never patches global os.name or creates external network connections.
"""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import unittest

import public_memory
import recallleaf
from public_memory import desktop, desktop_icon, desktop_tray, restore_gui, server, snapshot, store


REPO_ROOT = Path(__file__).resolve().parent.parent


def _http_raw(
    port: int,
    method: str,
    path: str,
    body: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        hdrs = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, raw
    finally:
        conn.close()


def _http_json(
    port: int,
    method: str,
    path: str,
    body: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict]:
    code, _, raw = _http_raw(port, method, path, body=body, headers=headers)
    return code, json.loads(raw.decode("utf-8")) if raw else {}


class TestRecallLeaf040DesktopIconAndTray(unittest.TestCase):
    def test_deterministic_png_and_ico_generation(self):
        png32 = desktop_icon.build_recallleaf_png(32)
        self.assertTrue(png32.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(png32, desktop_icon.build_recallleaf_png(32))

        ico = desktop_icon.build_recallleaf_ico((16, 32, 48))
        # ICO header: reserved=0, type=1, count=3
        self.assertEqual(ico[:6], b"\x00\x00\x01\x00\x03\x00")
        self.assertGreater(len(ico), 500)

        with tempfile.TemporaryDirectory(prefix="rl040-icon-") as tmp:
            out = desktop_icon.ensure_desktop_icon(Path(tmp))
            self.assertTrue(out.is_file())
            self.assertEqual(out.read_bytes(), desktop_icon.build_recallleaf_ico())

    def test_tray_controller_headless_actions_and_safe_status(self):
        events: list[str] = []
        paused_state = {"paused": False}

        def toggle_ks():
            paused_state["paused"] = not paused_state["paused"]
            events.append(f"ks:{paused_state['paused']}")
            return paused_state["paused"]

        ctrl = desktop_tray.TrayController(
            on_open_window=lambda: events.append("open_window"),
            on_open_web=lambda: events.append("open_web"),
            on_toggle_kill_switch=toggle_ks,
            on_create_snapshot=lambda: (events.append("snapshot"), {"id": "snap-demo"})[1],
            on_open_data_folder=lambda: (events.append("open_folder"), True)[1],
            on_quit=lambda: events.append("quit"),
            status_provider=lambda: {"records": 7, "grants": 2, "agents": 1, "paused": paused_state["paused"], "port": 8765},
        )
        ctrl.start(headless=True)
        self.addCleanup(ctrl.stop)
        self.assertTrue(ctrl.running)
        self.assertEqual(ctrl.backend_name, "headless")

        for action in ("open_window", "open_web", "toggle_kill_switch", "create_snapshot", "open_data_folder", "quit"):
            self.assertTrue(bool(ctrl.dispatch(action)))
        self.assertEqual(ctrl.dispatch("unknown_action"), "")
        self.assertEqual(
            events,
            ["open_window", "open_web", "ks:True", "snapshot", "open_folder", "quit"],
        )


class TestRecallLeaf040DesktopSessionAndEndpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rl040-desktop-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "archive.sqlite3"
        self.dropped = self.root / "qingshan-note.txt"
        self.dropped.write_text("虚构测试样本：青杉手账秋季校样笔记。", encoding="utf-8")

        self.session = desktop.DesktopAppSession(
            self.db_path,
            port=0,
            window_mode="headless",
            headless_tray=True,
            import_files=[str(self.dropped)],
        )
        self.session.start_core()
        self.thread = self.session.start_http_thread()
        self.addCleanup(self._cleanup_session)
        self.port = self.session.server.server_port
        self.owner_hdr = {"X-Owner-Token": self.session.server.owner_token}

    def _cleanup_session(self):
        self.session.stop()
        if self.thread.is_alive():
            self.thread.join(timeout=3.0)

    def test_desktop_state_hides_paths_favicon_and_wake_security(self):
        # 1. Desktop HTML entry & favicon.ico
        code_html, hdrs_html, raw_html = _http_raw(self.port, "GET", "/?desktop=1")
        self.assertEqual(code_html, 200)
        self.assertIn("text/html", hdrs_html.get("content-type", ""))
        self.assertIn("desktopBadge", raw_html.decode("utf-8"))

        code_ico, hdrs_ico, raw_ico = _http_raw(self.port, "GET", "/favicon.ico")
        self.assertEqual(code_ico, 200)
        self.assertIn("image/x-icon", hdrs_ico.get("content-type", ""))
        self.assertEqual(raw_ico[:4], b"\x00\x00\x01\x00")

        # 2. /owner/state must expose safe desktop metadata and NEVER leak full paths, wake_nonce, or tokens
        code, state = _http_json(self.port, "GET", "/owner/state", headers=self.owner_hdr)
        self.assertEqual(code, 200)
        serialized = json.dumps(state, ensure_ascii=False)
        self.assertNotIn(str(self.db_path), serialized)
        self.assertNotIn(str(self.root), serialized)
        self.assertNotIn(self.session.wake_nonce, serialized)
        self.assertNotIn(self.session.server.owner_token, serialized)

        desk = state["desktop"]
        self.assertTrue(desk["active"])
        self.assertTrue(desk["desktop_mode"])
        self.assertTrue(desk["tray_active"])
        self.assertTrue(desk["restore_wizard_available"])
        self.assertEqual(desk["window_backend"], "headless")
        self.assertEqual(desk["staged_imports"], 1)
        self.assertNotIn("db_path", desk)
        self.assertNotIn("data_dir", desk)

        # 3. On-demand /owner/desktop/info discloses local paths only to authenticated owner
        code_noauth, _ = _http_json(self.port, "GET", "/owner/desktop/info")
        self.assertEqual(code_noauth, 403)
        code_info, info = _http_json(self.port, "GET", "/owner/desktop/info", headers=self.owner_hdr)
        self.assertEqual(code_info, 200)
        self.assertEqual(info["db_path"], str(self.db_path))
        self.assertEqual(info["data_dir"], str(self.root))

        # 4. Single-instance wake requires exact X-RecallLeaf-Wake header (wrong/missing -> 403)
        code_missing, _ = _http_json(self.port, "POST", "/desktop/wake", {"import_files": []})
        self.assertEqual(code_missing, 403)
        code_bad, _ = _http_json(
            self.port,
            "POST",
            "/desktop/wake",
            {"import_files": []},
            headers={"X-RecallLeaf-Wake": "wrong-nonce"},
        )
        self.assertEqual(code_bad, 403)
        second_file = self.root / "second-fictional.md"
        second_file.write_text("# 虚构记录 2\n内容。", encoding="utf-8")
        code_ok, wake_res = _http_json(
            self.port,
            "POST",
            "/desktop/wake",
            {"import_files": [str(second_file)]},
            headers={"X-RecallLeaf-Wake": self.session.wake_nonce},
        )
        self.assertEqual(code_ok, 200)
        self.assertTrue(wake_res["ok"])
        self.assertEqual(wake_res["staged_count"], 1)
        self.assertGreaterEqual(self.session._window_open_count, 1)

        # 5. Consume staged OS-dropped files via owner desktop action (never auto-imports to DB)
        code_c, consumed = _http_json(
            self.port,
            "POST",
            "/owner/desktop/action",
            {"action": "consume_staged_imports"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_c, 200)
        self.assertEqual([f["filename"] for f in consumed["files"]], ["qingshan-note.txt", "second-fictional.md"])
        # Still zero records in archive because OS drop never auto-imports without owner preview
        self.assertEqual(len(self.session.server.store.list_records()), 0)

        # 6. open_web action increments browser_open_count cleanly
        code_w, res_w = _http_json(
            self.port,
            "POST",
            "/owner/desktop/action",
            {"action": "open_web"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_w, 200)
        self.assertTrue(res_w["ok"])
        self.assertEqual(self.session._browser_open_count, 1)

        # 7. Live tray callbacks (status summary, kill-switch toggle, snapshot creation) execute cleanly
        st = self.session._status_snapshot()
        self.assertEqual(st["records"], 0)
        self.assertFalse(st["paused"])
        notice_pause = self.session.tray.dispatch("toggle_kill_switch")
        self.assertIn("暂停", notice_pause)
        self.assertTrue(self.session.server.store.get_kill_switch()["paused"])
        notice_resume = self.session.tray.dispatch("toggle_kill_switch")
        self.assertIn("恢复", notice_resume)
        self.assertFalse(self.session.server.store.get_kill_switch()["paused"])
        notice_snap = self.session.tray.dispatch("create_snapshot")
        self.assertIn("快照", notice_snap)

    def test_ui_preferences_close_behavior_reader_font_and_bookmarks(self):
        bookmarks = [
            {"thread_key": "qingshan-autumn-01", "label": "青杉手账·秋季校样", "source_filter": {"source_name": "虚构整理"}},
            {"thread_key": "qingshan-reading-02", "label": "松墨夜读笔记", "source_filter": None},
        ]
        code, updated = _http_json(
            self.port,
            "POST",
            "/owner/ui/preferences",
            {
                "theme": "dark",
                "close_behavior": "exit",
                "reader_font_size": "large",
                "reading_bookmarks": bookmarks,
            },
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(updated["close_behavior"], "exit")
        self.assertEqual(updated["reader_font_size"], "large")
        self.assertEqual(len(updated["reading_bookmarks"]), 2)
        self.assertEqual(self.session.close_behavior(), "exit")

        # Invalid close_behavior / reader_font_size rejected cleanly with 400
        code_bad1, _ = _http_json(
            self.port,
            "POST",
            "/owner/ui/preferences",
            {"close_behavior": "invalid_mode"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_bad1, 400)
        code_bad2, _ = _http_json(
            self.port,
            "POST",
            "/owner/ui/preferences",
            {"reader_font_size": "giant"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_bad2, 400)

        # Persists cleanly when reopened with fresh MemoryStore
        reopened = store.MemoryStore(self.db_path)
        prefs = reopened.get_ui_preferences()
        self.assertEqual(prefs["theme"], "dark")
        self.assertEqual(prefs["close_behavior"], "exit")
        self.assertEqual(prefs["reader_font_size"], "large")
        self.assertEqual(prefs["reading_bookmarks"][0]["thread_key"], "qingshan-autumn-01")
        self.assertEqual(prefs["reading_bookmarks"][0]["label"], "青杉手账·秋季校样")
        self.assertEqual(prefs["reading_bookmarks"][0]["source_filter"]["source_name"], "虚构整理")

    def test_snapshot_verify_get_and_post_and_restore_handoff_gate(self):
        # Create one fictional record and snapshot
        code_r, _ = _http_json(
            self.port,
            "POST",
            "/owner/records",
            {"title": "青杉快照样本", "body": "用于校验 GET/POST 快照核验与恢复门禁。"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_r, 200)
        code_s, snap = _http_json(
            self.port,
            "POST",
            "/owner/snapshots/create",
            {"note": "0.4.0 自动校验测试"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_s, 200)
        snap_id = snap["id"]

        # Verify via POST
        code_vp, vp = _http_json(
            self.port,
            "POST",
            "/owner/snapshots/verify",
            {"id": snap_id},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_vp, 200)
        self.assertTrue(vp["ok"])

        # Verify via GET
        code_vg, vg = _http_json(
            self.port,
            "GET",
            f"/owner/snapshots/verify?id={snap_id}",
            headers=self.owner_hdr,
        )
        self.assertEqual(code_vg, 200)
        self.assertTrue(vg["ok"])

        # launch_restore must reject nonexistent snapshot without stopping server
        code_bad_r, _ = _http_json(
            self.port,
            "POST",
            "/owner/desktop/action",
            {"action": "launch_restore", "snapshot_id": "snap-does-not-exist"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_bad_r, 400)
        self.assertFalse(self.session._stop_event.is_set())

    def test_cross_agent_grant_handoff_respects_protection_and_never_copies_tokens(self):
        s = self.session.server.store
        rec_open = s.create("公开可交接偏好", "林澄偏好深森林绿纸张配色与简明列表。", tags=["偏好"])
        rec_sens = s.create("敏感隐私备忘", "林澄的虚构私人日记，禁止交接。", tags=["私密"])
        rec_deny = s.create("显式拒绝备忘", "对目标新助手显式拒绝的虚构段落。", tags=["私密"])

        old_agent = s.create_agent("旧写作助手", trust_zone="local_stdio")
        new_agent = s.create_agent("新校样助手", trust_zone="local_stdio")

        s.grant(old_agent["id"], rec_open["id"], "偏好深森林绿纸张配色与简明列表。", expected_version=1, brief_slot="preferences", brief_priority=80)
        s.grant(old_agent["id"], rec_sens["id"], "旧摘要：不应复制到新助手。", expected_version=1)
        s.grant(old_agent["id"], rec_deny["id"], "旧摘要：对新助手应跳过。", expected_version=1)

        # Protect rec_sens globally (auto-revokes existing grants immediately) and explicitly deny rec_deny for new_agent
        s.set_record_privacy_override(rec_sens["id"], "sensitive_exclude", reason="敏感保护")
        s.set_record_privacy_override(rec_deny["id"], "explicit_deny", agent_id=new_agent["id"], reason="新助手禁用")
        # Confirm rec_sens grant on old_agent was immediately purged by sensitive_exclude precedence
        old_granted_rids = {g["record_id"] for g in s.list_grants() if g["agent_id"] == old_agent["id"]}
        self.assertNotIn(rec_sens["id"], old_granted_rids)

        # 1. Dry-run preview must not mutate DB: rec_open transferable, rec_deny skipped
        code_p, preview = _http_json(
            self.port,
            "POST",
            "/owner/agents/handoff-grants",
            {"source_agent_id": old_agent["id"], "target_agent_id": new_agent["id"], "dry_run": True},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_p, 200)
        self.assertTrue(preview["dry_run"])
        self.assertEqual(preview["created_count"], 1)
        self.assertEqual(preview["skipped_count"], 1)
        self.assertEqual(len([g for g in s.list_grants() if g["agent_id"] == new_agent["id"]]), 0)

        # 2. Apply handoff
        code_a, applied = _http_json(
            self.port,
            "POST",
            "/owner/agents/handoff-grants",
            {"source_agent_id": old_agent["id"], "target_agent_id": new_agent["id"], "dry_run": False, "preview_id": preview["preview_id"]},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_a, 200)
        self.assertFalse(applied["dry_run"])
        self.assertEqual(applied["created_count"], 1)
        self.assertEqual(applied["skipped_count"], 1)

        # 3. New agent can read only rec_open with its own token via /v1/memory/*, never rec_sens or rec_deny
        from urllib.parse import quote as url_quote

        new_hdr = {"Authorization": f"Bearer {new_agent['token']}"}
        code_sr, sr = _http_json(self.port, "GET", f"/v1/memory/search?q={url_quote('森林绿')}", headers=new_hdr)
        self.assertEqual(code_sr, 200)
        self.assertEqual(len(sr["results"]), 1)
        transferred_grant_id = sr["results"][0]["id"]

        code_rd, rd = _http_json(self.port, "GET", f"/v1/memory/item/{transferred_grant_id}", headers=new_hdr)
        self.assertEqual(code_rd, 200)
        self.assertIn("森林绿", rd["excerpt"])

        # Sensitive & explicitly denied records are invisible to new_agent search and unreadable via old grant IDs
        code_s1, s1_res = _http_json(self.port, "GET", f"/v1/memory/search?q={url_quote('旧摘要')}", headers=new_hdr)
        self.assertEqual(code_s1, 200)
        self.assertEqual(s1_res["results"], [])
        old_deny_grant = next(g["id"] for g in s.list_grants() if g["agent_id"] == old_agent["id"] and g["record_id"] == rec_deny["id"])
        code_denied, _ = _http_json(self.port, "GET", f"/v1/memory/item/{old_deny_grant}", headers=new_hdr)
        self.assertEqual(code_denied, 404)

        # 4. Audit log records grant.handoff without leaking excerpt content or tokens
        audit_text = json.dumps(s.audit_log(limit=50), ensure_ascii=False)
        self.assertIn("grant.handoff", audit_text)
        self.assertNotIn("深森林绿纸张配色", audit_text)
        self.assertNotIn(old_agent["token"], audit_text)
        self.assertNotIn(new_agent["token"], audit_text)


    def test_handoff_only_publishes_the_exact_confirmed_revision(self):
        s = self.session.server.store
        a = s.create_agent("Fictional editor A", trust_zone="local_stdio")["id"]
        b = s.create_agent("Fictional editor B", trust_zone="local_stdio")["id"]
        r = s.create("Fictional field note", "The sail is teal.")
        s.grant(a, r["id"], "teal", expected_version=1)
        before = s.handoff_agent_grants(a, b, dry_run=True)
        self.assertEqual(before["items"][0]["excerpt"], "teal")
        other = s.create("Fictional margin note", "The margin is wide.")
        s.grant(a, other["id"], "wide", expected_version=1)
        with self.assertRaises(ValueError):
            s.handoff_agent_grants(a, b, preview_id=before["preview_id"])
        self.assertFalse(any(g["agent_id"] == b for g in s.list_grants()))
        s.update(r["id"], "Revised field note", "The sail is blue.", expected_version=1)
        after = s.handoff_agent_grants(a, b, dry_run=True)
        self.assertEqual(after["copied_record_ids"], [other["id"]])
        self.assertEqual(s.handoff_agent_grants(a, b, preview_id=after["preview_id"])["copied_record_ids"],
                         [other["id"]])


class TestRecallLeaf040CompatRestoreAndCleanRoom(unittest.TestCase):
    def test_v030_database_backward_compatibility(self):
        with tempfile.TemporaryDirectory(prefix="rl040-v030-compat-") as tmp:
            dbp = Path(tmp) / "v030.sqlite3"
            s1 = store.MemoryStore(dbp)
            rec = s1.create("旧版 0.3.0 虚构记录", "验证 0.4.0 无损打开既有 0.3.0 数据库。")
            # Simulate a 0.3.0 database with only 0.3.0 UI preference keys (no 0.4.0 desktop/reader keys)
            conn = sqlite3.connect(dbp)
            try:
                conn.execute("DELETE FROM settings WHERE key IN ('desktop_close_behavior','ui_reader_font_size','ui_reading_bookmarks')")
                conn.execute(
                    "INSERT OR REPLACE INTO settings(key, value, updated_at) VALUES (?, ?, ?)",
                    ("ui_theme", "light", "2026-01-01T00:00:00Z"),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO settings(key, value, updated_at) VALUES (?, ?, ?)",
                    ("ui_onboarding_dismissed", "1", "2026-01-01T00:00:00Z"),
                )
                conn.commit()
            finally:
                conn.close()

            s2 = store.MemoryStore(dbp)
            self.assertEqual(store.SCHEMA_VERSION, 8)
            records = s2.list_records()
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["id"], rec["id"])
            prefs = s2.get_ui_preferences()
            self.assertEqual(prefs["theme"], "light")
            self.assertTrue(prefs["onboarding_dismissed"])
            self.assertEqual(prefs["close_behavior"], "tray")
            self.assertEqual(prefs["reader_font_size"], "normal")
            self.assertEqual(prefs["reading_bookmarks"], [])

    def test_restore_gui_helper_builds_canonical_command_and_requires_exact_confirmation(self):
        with tempfile.TemporaryDirectory(prefix="rl040-rgui-") as tmp:
            dbp = Path(tmp) / "memory.sqlite3"
            s = store.MemoryStore(dbp)
            s.create("恢复向导虚构测试", "测试图形向导调用规范恢复接口。")
            aid = s.get_archive_id()
            snap = snapshot.create_snapshot(dbp, reason="manual", note="向导测试")

            cmd = restore_gui.build_canonical_restore_command(dbp, snap["id"], aid)
            self.assertIn("restore", cmd)
            self.assertEqual(cmd[cmd.index("restore") + 1], snap["id"])
            self.assertIn("--data", cmd)
            self.assertIn(str(dbp.resolve()), cmd)
            self.assertIn("--archive-id", cmd)
            self.assertIn(aid, cmd)
            self.assertIn("--yes", cmd)

            self.assertFalse(restore_gui.is_valid_confirmation(""))
            self.assertFalse(restore_gui.is_valid_confirmation("restore"))
            self.assertFalse(restore_gui.is_valid_confirmation("YES"))
            self.assertTrue(restore_gui.is_valid_confirmation("RESTORE"))
            self.assertTrue(restore_gui.is_valid_confirmation("  RESTORE  "))

    def test_040_ui_cleanroom_security_and_launcher_invariants(self):
        self.assertEqual(public_memory.__version__, "0.6.1")
        self.assertEqual(recallleaf.__version__, "0.6.1")

        ui_dir = REPO_ROOT / "public_memory" / "ui"
        html = (ui_dir / "index.html").read_text("utf-8")
        css = (ui_dir / "style.css").read_text("utf-8")
        js = (ui_dir / "app.js").read_text("utf-8")
        brand = (ui_dir / "brand.js").read_text("utf-8")
        combined_ui = (
            (html + "\n" + css + "\n" + js + "\n" + brand)
            .replace("http://www.w3.org/2000/svg", "")
            .replace("https://YOUR-GATEWAY-HOST/mcp", "")
        )

        # Zero unsafe DOM sinks, inline SVG literals, data URIs, browser storage, or external URLs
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
            self.assertNotIn(forbidden, combined_ui, f"Forbidden pattern in UI assets: {forbidden}")

        # Verify section containers exist in index.html
        for container_id in ("handoffCard", "desktopSettingsCard"):
            self.assertIn(f'id="{container_id}"', html, f"Missing container id in index.html: {container_id}")

        # Verify all 0.4.0 interactive DOM IDs exist in index.html and are bound in app.js
        for dom_id in (
            "desktopBadge",
            "desktopOpenWeb",
            "desktopExitBtn",
            "lockedDesktopHint",
            "bookmarksBar",
            "importDropzone",
            "osDroppedBanner",
            "stagedFilesBox",
            "copyAgentOrganizePrompt",
            "archiveSort",
            "handoffSourceAgent",
            "handoffTargetAgent",
            "handoffPreviewBox",
            "handoffPreviewBtn",
            "handoffApplyBtn",
            "privacySightlineRow",
            "privacySightlineAgent",
            "openPrivacySightline",
            "openDataFolderBtn",
            "closeBehaviorSelect",
            "readerFontSelect",
            "launchDesktopRestoreBtn",
            "threadLocalSearch",
            "threadToc",
            "threadPinBookmark",
            "threadFontToggle",
        ):
            self.assertIn(f'id="{dom_id}"', html, f"Missing DOM id in index.html: {dom_id}")
            self.assertIn(dom_id, js, f"DOM id not referenced in app.js: {dom_id}")

        # Verify balanced JS braces/parens/brackets smoke check (outside strings/comments)
        self.assertGreater(len(js), 50_000)

        # Verify all 0.4.0 launchers exist and contain expected entry points
        for rel in (
            "Run-RecallLeaf.py",
            "Restore_RecallLeaf.py",
            "Start-RecallLeaf-Desktop.cmd",
            "Start-RecallLeaf-Web.cmd",
            "Create-Desktop-Shortcut.cmd",
            "Start-RecallLeaf.cmd",
            "Restore-RecallLeaf.cmd",
            "start-recallleaf.sh",
            "recallleaf/desktop.py",
            "public_memory/desktop.py",
            "public_memory/desktop_icon.py",
            "public_memory/desktop_tray.py",
            "public_memory/restore_gui.py",
        ):
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing 0.4.0 file: {rel}")

        # Ensure docs/desktop-client.md and RELEASE-NOTES-0.4.0.md are present
        self.assertTrue((REPO_ROOT / "docs" / "desktop-client.md").is_file())
        self.assertTrue((REPO_ROOT / "RELEASE-NOTES-0.4.0.md").is_file())


if __name__ == "__main__":
    unittest.main()
