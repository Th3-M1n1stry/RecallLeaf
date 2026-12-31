"""RecallLeaf 0.1.4 brand-merge compatibility and first-time user experience tests.

All fixtures are 100% fictional (synthetic ceramicist persona) with disposable temporary DBs.
"""
from __future__ import annotations

import base64
import contextlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import unittest
from unittest import mock

import public_memory
import recallleaf
from public_memory import mcp, mcp_http, server


def _request(port: int, method: str, path: str, *, headers=None, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        return resp.status, json.loads(data.decode("utf-8")) if data else None
    finally:
        conn.close()


class TestRecallLeaf014BrandCompat(unittest.TestCase):
    def test_version_and_mcp_server_info_brand_alignment(self):
        self.assertEqual(public_memory.__version__, "0.3.0")
        self.assertEqual(recallleaf.__version__, "0.3.0")

        dummy_api = mcp.LocalAPI("http://127.0.0.1:8765", "synthetic-token-015-abcdef")
        session = mcp.Session(dummy_api)
        init = session.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05"},
            }
        )
        self.assertEqual(
            init["result"]["serverInfo"],
            {"name": "recallleaf-public-memory", "version": "0.3.0"},
        )

        with tempfile.TemporaryDirectory(prefix="recallleaf-015-http-") as tmp:
            store = server.MemoryStore(Path(tmp) / "test.sqlite3")
            agent = store.create_agent("合成测试助手", trust_zone="local_stdio")
            status, body, _ = mcp_http.handle_mcp_http_request(
                store,
                agent["token"],
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                },
                via_remote=False,
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                body["result"]["serverInfo"],
                {"name": "recallleaf-public-memory", "version": "0.3.0"},
            )

    def test_default_database_zero_migration_compat(self):
        with tempfile.TemporaryDirectory(prefix="recallleaf-015-dbpath-") as tmp:
            base = Path(tmp)
            # 1) POSIX layout tested without mutating global os.name (safe on Windows & POSIX)
            fresh_posix = server.default_database(env={}, home=base, platform_name="posix")
            self.assertEqual(fresh_posix, base / ".local" / "share" / "RecallLeaf" / "memory.sqlite3")

            legacy_posix = base / ".local" / "share" / "MnemosynePublic" / "memory.sqlite3"
            legacy_posix.parent.mkdir(parents=True, exist_ok=True)
            legacy_posix.write_bytes(b"synthetic-marker")
            self.assertEqual(
                server.default_database(env={}, home=base, platform_name="posix"),
                legacy_posix,
            )

            fresh_posix.parent.mkdir(parents=True, exist_ok=True)
            fresh_posix.write_bytes(b"new-marker")
            self.assertEqual(
                server.default_database(env={}, home=base, platform_name="posix"),
                fresh_posix,
            )

            # 2) Windows layout tested safely on both Windows and POSIX hosts
            win_local = base / "win_local"
            fresh_win = server.default_database(
                env={"LOCALAPPDATA": str(win_local)}, home=base, platform_name="nt"
            )
            self.assertEqual(fresh_win, win_local / "RecallLeaf" / "memory.sqlite3")
            legacy_win = win_local / "MnemosynePublic" / "memory.sqlite3"
            legacy_win.parent.mkdir(parents=True, exist_ok=True)
            legacy_win.write_bytes(b"legacy-win")
            self.assertEqual(
                server.default_database(
                    env={"LOCALAPPDATA": str(win_local)}, home=base, platform_name="nt"
                ),
                legacy_win,
            )

            # 3) Explicit RECALLLEAF_DATA_PATH always overrides
            explicit = base / "custom" / "override.sqlite3"
            self.assertEqual(
                server.default_database(
                    env={"RECALLLEAF_DATA_PATH": str(explicit)}, home=base, platform_name="posix"
                ),
                explicit,
            )

    def test_port_in_use_friendly_exit_code_2(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        busy_port = sock.getsockname()[1]
        self.addCleanup(sock.close)

        with tempfile.TemporaryDirectory(prefix="recallleaf-015-port-") as tmp:
            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                with self.assertRaises(SystemExit) as ctx:
                    server.main(["--data", str(Path(tmp) / "p.sqlite3"), "--port", str(busy_port), "--no-browser"])
            self.assertEqual(ctx.exception.code, 2)
            msg = err_buf.getvalue()
            self.assertIn(str(busy_port), msg)
            self.assertIn("--port", msg)


class TestRecallLeaf014UXEndpointsAndFTUE(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="recallleaf-014-ux-")
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "ftue.sqlite3"
        self.srv = server.MemoryHTTPServer(self.db_path, 0)
        self.addCleanup(self.srv.server_close)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_port
        self.owner_hdr = {"X-Owner-Token": self.srv.owner_token}

    def test_owner_state_runtime_metadata_has_no_private_path_or_token(self):
        code, state = _request(self.port, "GET", "/owner/state", headers=self.owner_hdr)
        self.assertEqual(code, 200)
        rt = state["runtime"]
        self.assertEqual(rt["version"], "0.3.0")
        self.assertEqual(rt["port"], self.port)
        self.assertTrue(rt["db_label"].endswith("/ftue.sqlite3"))
        self.assertIn(rt["install_mode"], ("source", "installed"))
        self.assertTrue(Path(rt["mcp_entry_script"]).is_file())
        self.assertNotIn(str(self.db_path), json.dumps(state))
        self.assertNotIn(self.srv.owner_token, json.dumps(state))

    def test_owner_search_preview_isolation_and_zero_audit_pollution(self):
        code, rec = _request(
            self.port,
            "POST",
            "/owner/records",
            headers=self.owner_hdr,
            body={
                "title": "景德镇试釉记录",
                "body": "合成原文含未公开配方编号窑-09，以及青釉退火温度偏好。",
                "occurred_at": "2026-10-15",
                "record_kind": "fact",
                "tags": ["陶艺", "试釉"],
            },
        )
        self.assertEqual(code, 200)
        _, agent_a = _request(
            self.port,
            "POST",
            "/owner/agents",
            headers=self.owner_hdr,
            body={"name": "工坊整理助手", "trust_zone": "local_stdio"},
        )
        _, agent_b = _request(
            self.port,
            "POST",
            "/owner/agents",
            headers=self.owner_hdr,
            body={"name": "日常陪伴助手", "trust_zone": "cloud_llm"},
        )
        code, _ = _request(
            self.port,
            "POST",
            "/owner/grants",
            headers=self.owner_hdr,
            body={
                "agent_id": agent_a["id"],
                "record_id": rec["id"],
                "version": rec["version"],
                "excerpt": "偏好低温缓慢退火青釉质感。",
                "brief_slot": "preferences",
                "brief_priority": 80,
                "citation_label": "试釉笔记·2026秋",
            },
        )
        self.assertEqual(code, 200)

        audit_count_before = len(self.srv.store.audit_log(limit=200))

        # Preview search for Agent A matches granted excerpt, never original private text
        code, hit = _request(
            self.port,
            "GET",
            f"/owner/search-preview?agent_id={agent_a['id']}&q=%E9%9D%92%E9%87%89&limit=10",
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(hit["results"]), 1)
        self.assertEqual(hit["results"][0]["excerpt"], "偏好低温缓慢退火青釉质感。")
        self.assertEqual(hit["results"][0]["brief_slot"], "preferences")

        code, miss_private = _request(
            self.port,
            "GET",
            f"/owner/search-preview?agent_id={agent_a['id']}&q=%E7%AA%91-09&limit=10",
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(miss_private["results"], [])

        # Agent B has zero grants -> preview returns empty
        code, miss_b = _request(
            self.port,
            "GET",
            f"/owner/search-preview?agent_id={agent_b['id']}&q=&limit=10",
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(miss_b["results"], [])

        # Owner search preview must NOT pollute audit log
        self.assertEqual(len(self.srv.store.audit_log(limit=200)), audit_count_before)

    def test_note_archive_and_restore_lifecycle_and_ftue_closed_loop(self):
        # 1) Create fictional record + generic V1 JSON import
        _, rec = _request(
            self.port,
            "POST",
            "/owner/records",
            headers=self.owner_hdr,
            body={
                "title": "秋日拉坯进度",
                "body": "合成角色苏砚本周计划完成三只茶碗素烧。",
                "occurred_at": "2026-11-02",
                "record_kind": "fact",
                "tags": ["陶艺"],
            },
        )
        bundle = {
            "schema_version": 1,
            "records": [
                {
                    "title": "外部整理样本",
                    "body": "由用户自己的 Agent 整理为标准 V1 JSON 的合成片段。",
                    "occurred_at": "2026-11-03",
                    "kind": "agent_inferred",
                    "tags": ["导入"],
                    "provenance": {"source_name": "synthetic-chat", "source_type": "chat", "external_id": "s-1"},
                }
            ],
        }
        code, imported = _request(
            self.port,
            "POST",
            "/owner/import",
            headers=self.owner_hdr,
            body={
                "filename": "synthetic-v1.json",
                "data_b64": base64.b64encode(json.dumps(bundle).encode("utf-8")).decode("ascii"),
                "mode": "records",
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(imported["records"]), 1)

        # 2) Create two Agents; enable autonomous notes on Agent 1 only
        _, a1 = _request(
            self.port,
            "POST",
            "/owner/agents",
            headers=self.owner_hdr,
            body={"name": "Codex-工坊整理", "trust_zone": "local_stdio"},
        )
        _, a2 = _request(
            self.port,
            "POST",
            "/owner/agents",
            headers=self.owner_hdr,
            body={"name": "Antigravity-日常陪伴", "trust_zone": "cloud_llm"},
        )
        code, _ = _request(
            self.port,
            "POST",
            "/owner/agents/notes-permission",
            headers=self.owner_hdr,
            body={"id": a1["id"], "allowed": True},
        )
        self.assertEqual(code, 200)

        # 3) Agent 1 writes a handoff note; Agent 2 cannot see it yet
        code, note = _request(
            self.port,
            "POST",
            "/v1/notes",
            headers={"Authorization": f"Bearer {a1['token']}"},
            body={
                "note_type": "handoff",
                "title": "下周烧窑提醒",
                "body": "素烧前建议提醒苏砚检查底部修足厚度。",
                "tags": ["交接", "陶艺"],
            },
        )
        self.assertEqual(code, 200)
        code, b_notes_before = _request(
            self.port,
            "GET",
            "/v1/notes?scope=shared",
            headers={"Authorization": f"Bearer {a2['token']}"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(b_notes_before["notes"], [])

        # 4) Owner explicitly authorizes cross-Agent handoff into Agent 2's Startup Brief
        code, ng = _request(
            self.port,
            "POST",
            "/owner/note-grants",
            headers=self.owner_hdr,
            body={
                "reader_agent_id": a2["id"],
                "note_id": note["id"],
                "note_version": note["version"],
                "excerpt": "素烧前提醒检查茶碗底部修足厚度。",
                "include_in_brief": True,
                "share_author_label": True,
            },
        )
        self.assertEqual(code, 200)
        self.assertIn("id", ng)

        code, brief_a2 = _request(
            self.port,
            "GET",
            "/v1/memory/brief",
            headers={"Authorization": f"Bearer {a2['token']}"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(brief_a2["handoff_notes"]), 1)
        self.assertEqual(brief_a2["handoff_notes"][0]["author_agent"], "Codex-工坊整理")

        # 5) Owner archives the note -> status changes AND existing cross-Agent handoff immediately invalidates
        code, archived = _request(
            self.port,
            "POST",
            "/owner/notes/status",
            headers=self.owner_hdr,
            body={"id": note["id"], "status": "archived"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(archived["status"], "archived")

        code, brief_after_archive = _request(
            self.port,
            "GET",
            "/v1/memory/brief",
            headers={"Authorization": f"Bearer {a2['token']}"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(brief_after_archive["handoff_notes"], [])

        # 6) Owner restores note to active -> does NOT silently re-enable old handoff grant
        code, restored = _request(
            self.port,
            "POST",
            "/owner/notes/status",
            headers=self.owner_hdr,
            body={"id": note["id"], "status": "active"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(restored["status"], "active")

        code, brief_after_restore = _request(
            self.port,
            "GET",
            "/v1/memory/brief",
            headers={"Authorization": f"Bearer {a2['token']}"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(brief_after_restore["handoff_notes"], [])

        # 7) Kill switch blocks Agent 1 & Agent 2 cleanly
        code, _ = _request(
            self.port,
            "POST",
            "/owner/kill-switch",
            headers=self.owner_hdr,
            body={"paused": True},
        )
        self.assertEqual(code, 200)
        code, _ = _request(
            self.port,
            "GET",
            "/v1/memory/brief",
            headers={"Authorization": f"Bearer {a2['token']}"},
        )
        self.assertEqual(code, 403)

        # Verify audit captured note.status action
        _, final_state = _request(self.port, "GET", "/owner/state", headers=self.owner_hdr)
        actions = {e["action"] for e in final_state["audit"]}
        self.assertIn("note.status", actions)
        self.assertEqual(len(final_state["records"]), 2)
        self.assertEqual(rec["version"], 1)


class TestRecallLeaf014UIStaticInvariants(unittest.TestCase):
    def test_ui_dom_ids_and_zero_browser_storage(self):
        ui_dir = Path(__file__).resolve().parents[1] / "public_memory" / "ui"
        html = (ui_dir / "index.html").read_text(encoding="utf-8")
        js = (ui_dir / "app.js").read_text(encoding="utf-8")
        bc = (ui_dir / "browser-check.cjs").read_text(encoding="utf-8")

        self.assertRegex(html, r"<title>[^<]*RecallLeaf[^<]*</title>")
        for forbidden in ("localStorage", "sessionStorage", "document.cookie", "innerHTML", "outerHTML"):
            self.assertNotIn(forbidden, js, f"forbidden browser API in app.js: {forbidden}")

        html_ids = set(re.findall(r'\bid="([^"]+)"', html))
        js_ids = set(re.findall(r"\$\('([^']+)'\)", js))
        bc_ids = set(re.findall(r"'#([A-Za-z0-9_-]+)'", bc))

        self.assertEqual(js_ids - html_ids, set(), f"Missing HTML IDs referenced by app.js: {js_ids - html_ids}")
        self.assertEqual(bc_ids - html_ids, set(), f"Missing HTML IDs referenced by browser-check.cjs: {bc_ids - html_ids}")


if __name__ == "__main__":
    unittest.main()
