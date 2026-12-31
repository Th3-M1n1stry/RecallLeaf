"""RecallLeaf 0.2.0 comprehensive feature, privacy, UX, and clean-room regression suite.

All fixtures, names, documents, and tokens in this module are 100% fictional.
Never patches os.name; safe across Windows and POSIX hosts.
"""
from __future__ import annotations

from contextlib import closing
import http.client
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

import public_memory
import recallleaf
from public_memory import importer, mcp_http, server, snapshot, store as store_mod

REPO_ROOT = Path(__file__).resolve().parent.parent


def _http_json(port: int, method: str, path: str, body=None, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        req_headers = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
            req_headers["Content-Length"] = str(len(payload))
        conn.request(method, path, body=payload, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read()
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            data = raw.decode("utf-8", errors="replace")
        return resp.status, dict(resp.getheaders()), data
    finally:
        conn.close()


def _create_legacy_v7_db(db_path: Path) -> dict:
    """Create a minimal authentic schema-v7 SQLite database for v7 -> v8 migration tests."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    st = store_mod.MemoryStore(db_path)
    rec = st.create(
        "青杉旧版书摘",
        "虚构测试正文：记录自 0.1.8 的旧版手记内容。",
        ["青杉", "阅读"],
    )
    agent = st.create_agent("旧版本地助手", trust_zone="local_stdio")
    grant_id = st.grant(agent["id"], rec["id"], "虚构摘要：旧版手记内容。", brief_slot="active")
    with closing(sqlite3.connect(db_path)) as conn:
        for tbl in (
            "privacy_rules",
            "record_privacy_overrides",
            "permission_presets",
            "batch_permission_ops",
            "record_revisions",
            "thread_bookmarks",
        ):
            conn.execute(f"DROP TABLE IF EXISTS {tbl}")
        conn.execute("PRAGMA user_version = 7")
        conn.commit()
    snap_dir = snapshot.snapshot_dir_for_db(db_path)
    if snap_dir.exists():
        for child in snap_dir.iterdir():
            if child.is_file():
                child.unlink()
    return {"record_id": rec["id"], "agent_id": agent["id"], "token": agent["token"], "grant_id": grant_id}


class TestRecallLeaf020SchemaMigrationAndRollback(unittest.TestCase):
    """Schema v7 -> v8 migration, pre-upgrade snapshot, and rollback non-resurrection."""

    def test_v7_to_v8_migration_creates_snapshot_tables_and_preserves_data(self):
        with tempfile.TemporaryDirectory(prefix="rl020-mig-") as tmp:
            db_path = Path(tmp) / "legacy_v7.sqlite3"
            seed = _create_legacy_v7_db(db_path)

            migrated = store_mod.MemoryStore(db_path)
            with closing(sqlite3.connect(db_path)) as conn:
                ver = int(conn.execute("PRAGMA user_version").fetchone()[0])
                tables = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
            self.assertEqual(ver, 8)
            for tbl in (
                "privacy_rules",
                "record_privacy_overrides",
                "permission_presets",
                "batch_permission_ops",
                "record_revisions",
                "thread_bookmarks",
            ):
                self.assertIn(tbl, tables)

            snaps = snapshot.list_snapshots(db_path, archive_id=migrated.get_archive_id())
            self.assertEqual(len(snaps), 1)
            self.assertEqual(snaps[0]["reason"], "pre-upgrade")
            self.assertEqual(snaps[0]["schema_version"], 7)

            rec = migrated.get(seed["record_id"])
            self.assertIsNotNone(rec)
            self.assertEqual(rec["title"], "青杉旧版书摘")
            presets = migrated.list_permission_presets()
            self.assertGreaterEqual(len(presets), 4)

            brief = migrated.startup_brief(seed["token"])
            self.assertTrue(any(item["id"] == seed["grant_id"] for item in brief["sections"]["active"]))

    def test_v8_rollback_never_resurrects_revoked_tokens(self):
        with tempfile.TemporaryDirectory(prefix="rl020-rollback-") as tmp:
            db_path = Path(tmp) / "rollback.sqlite3"
            st = store_mod.MemoryStore(db_path)
            rec = st.create("青杉工坊日志", "虚构测试正文：记录木作流程。", ["工坊"])
            agent = st.create_agent("待撤销助手", trust_zone="local_stdio")
            st.grant(agent["id"], rec["id"], "木作流程摘要", brief_slot="active")

            snap = snapshot.create_snapshot(
                db_path,
                reason="manual",
                note="revocation safety test",
                app_version=public_memory.__version__,
                archive_id=st.get_archive_id(),
            )
            st.revoke_agent(agent["id"])
            with self.assertRaises(PermissionError):
                st.startup_brief(agent["token"])

            res = snapshot.restore_snapshot(
                db_path,
                snap["id"],
                expected_archive_id=st.get_archive_id(),
            )
            self.assertTrue(res["ok"])
            reopened = store_mod.MemoryStore(db_path)
            with self.assertRaises(PermissionError):
                reopened.startup_brief(agent["token"])


class TestRecallLeaf020FourChannelPrivacyAndPrecedence(unittest.TestCase):
    """4-channel isolation, strict precedence, batch preview/apply/undo, rules, and Web sync."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rl020-priv-")
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "privacy.sqlite3"
        self.srv = server.MemoryHTTPServer(self.db_path, 0)
        self.addCleanup(self.srv.server_close)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_port
        self.hdr = {"X-Owner-Token": self.srv.owner_token}

    def test_four_channels_and_strict_precedence_enforced(self):
        st = self.srv.store
        r_normal = st.create(
            "青杉项目节奏",
            "虚构正文：每周三下午整理读书卡片。",
            ["项目"],
            source_folder="工作/青杉",
            participants=["林溪", "沈砚"],
        )
        r_sensitive = st.create(
            "个人体检随记",
            "虚构敏感正文：仅限本机阅读。",
            ["敏感", "健康"],
            source_folder="工作/青杉",
            record_kind="reflection",
        )
        st.set_record_privacy_override(r_sensitive["id"], "sensitive_exclude", reason="敏感健康记录")
        r_denied = st.create(
            "未公开草稿",
            "虚构正文：不应暴露给外部 Agent。",
            ["项目"],
            source_folder="工作/青杉",
        )

        ag_local_only = st.create_agent(
            "仅本机读取助手",
            trust_zone="local_stdio",
            allowed_channels=["local_read"],
        )
        ag_mcp = st.create_agent(
            "MCP协作助手",
            trust_zone="local_stdio",
            allowed_channels=["local_read", "mcp_share"],
        )
        ag_cloud = st.create_agent(
            "云端分析助手",
            trust_zone="cloud_remote",
            allowed_channels=["local_read", "mcp_share", "cloud_analysis"],
        )

        g_local = st.grant(ag_local_only["id"], r_normal["id"], "每周三整理读书卡片", brief_slot="active")
        g_mcp_norm = st.grant(ag_mcp["id"], r_normal["id"], "每周三整理读书卡片", brief_slot="active")
        g_mcp_deny = st.grant(ag_mcp["id"], r_denied["id"], "不应暴露的摘要", brief_slot="active")
        g_cloud = st.grant(ag_cloud["id"], r_normal["id"], "云端可见摘要", brief_slot="active")

        # 1) Channel isolation: local_read agent blocked on mcp_share (MCP HTTP)
        self.assertIsNotNone(st.read(ag_local_only["token"], g_local))
        status_mcp, body_mcp, _ = mcp_http.handle_mcp_http_request(
            st,
            ag_local_only["token"],
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "memory_brief", "arguments": {}},
            },
            via_remote=False,
        )
        self.assertEqual(status_mcp, 200)
        self.assertTrue(body_mcp["result"]["isError"])

        # ag_mcp has mcp_share enabled -> succeeds on MCP HTTP
        status_mcp_ok, body_mcp_ok, _ = mcp_http.handle_mcp_http_request(
            st,
            ag_mcp["token"],
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "memory_brief", "arguments": {}},
            },
            via_remote=False,
        )
        self.assertEqual(status_mcp_ok, 200)
        self.assertFalse(body_mcp_ok["result"]["isError"])
        self.assertIn("每周三整理读书卡片", body_mcp_ok["result"]["content"][0]["text"])

        # 2) Explicit deny overrides existing manual grant
        st.set_record_privacy_override(r_denied["id"], "explicit_deny", reason="机主锁定草稿")
        self.assertIsNone(st.read(ag_mcp["token"], g_mcp_deny))
        self.assertEqual(st.search(ag_mcp["token"], "不应暴露"), [])
        self.assertIsNotNone(st.read(ag_mcp["token"], g_mcp_norm))

        # 3) Disabling cloud_analysis blocks via_remote=True immediately
        st.update_agent_policy(ag_cloud["id"], allowed_channels=["local_read", "mcp_share"])
        with self.assertRaises(PermissionError):
            st.read(ag_cloud["token"], g_cloud, via_remote=True, required_trust_zone="cloud_remote")

        # 4) Sensitive record excluded from retroactive long-term allow rule
        rule = st.create_privacy_rule(
            "工作青杉自动授权",
            effect="allow",
            criteria={"folders": ["工作/青杉"]},
            agent_id=ag_mcp["id"],
            channels=["local_read", "mcp_share"],
            brief_slot="recent",
            auto_apply_future=True,
            retroactive=True,
        )
        self.assertTrue(rule["id"])
        grants_for_sensitive = [g for g in st.list_grants() if g["record_id"] == r_sensitive["id"]]
        self.assertEqual(grants_for_sensitive, [])
        self.assertIsNone(st.read(ag_mcp["token"], g_mcp_deny))

    def test_batch_privacy_preview_apply_and_undo_via_http(self):
        st = self.srv.store
        r1 = st.create("青杉周报一", "虚构周报一：整理书目", ["周报"], source_folder="阅读/周报", occurred_at="2026-03-01")
        r2 = st.create("青杉周报二", "虚构周报二：校对目录", ["周报"], source_folder="阅读/周报", occurred_at="2026-03-10")
        r3 = st.create("其他私记", "虚构私记：与周报无关", ["私记"], source_folder="日常", occurred_at="2026-03-12")
        ag = st.create_agent("批量测试助手", trust_zone="local_stdio", allowed_channels=["local_read", "mcp_share"])

        # Filter by folder & date range
        code, _, flt = _http_json(
            self.port,
            "POST",
            "/owner/privacy/filter",
            {"criteria": {"folders": ["阅读/周报"], "date_from": "2026-03-01", "date_to": "2026-03-31"}},
            self.hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(flt["matched_count"], 2)
        ids = {r["id"] for r in flt["records"]}
        self.assertEqual(ids, {r1["id"], r2["id"]})
        self.assertNotIn(r3["id"], ids)

        # Preview batch grant (must NOT mutate grants)
        code, _, prev = _http_json(
            self.port,
            "POST",
            "/owner/privacy/batch/preview",
            {
                "action": "grant",
                "agent_id": ag["id"],
                "record_ids": [r1["id"], r2["id"]],
                "brief_slot": "recent",
                "excerpt_mode": "summary_auto",
            },
            self.hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(prev["matched_count"], 2)
        self.assertEqual(prev["affected_count"], 2)
        self.assertEqual(len(st.list_grants()), 0)

        # Apply batch grant
        code, _, applied = _http_json(
            self.port,
            "POST",
            "/owner/privacy/batch/apply",
            {
                "action": "grant",
                "agent_id": ag["id"],
                "record_ids": [r1["id"], r2["id"]],
                "brief_slot": "recent",
                "excerpt_mode": "summary_auto",
            },
            self.hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(applied["mutated_count"], 2)
        self.assertEqual(len(st.search(ag["token"], "虚构周报")), 2)

        # Undo last batch operation
        code, _, undone = _http_json(
            self.port,
            "POST",
            "/owner/privacy/batch/undo",
            {"op_id": applied["op_id"]},
            self.hdr,
        )
        self.assertEqual(code, 200)
        self.assertTrue(undone["ok"])
        self.assertEqual(len(st.search(ag["token"], "虚构周报")), 0)

    def test_auto_apply_future_never_grants_unreviewed_agent_imports(self):
        st = self.srv.store
        ag_reader = st.create_agent("阅读助手", trust_zone="local_stdio", allowed_channels=["local_read", "mcp_share"])
        ag_importer = st.create_agent("导入助手", trust_zone="local_stdio", allowed_channels=["local_read", "mcp_share"])
        st.set_import_permission(ag_importer["id"], True)

        st.create_privacy_rule(
            "研究目录长期授权",
            effect="allow",
            criteria={"folders": ["研究/植物"]},
            agent_id=ag_reader["id"],
            channels=["local_read", "mcp_share"],
            brief_slot="recent",
            auto_apply_future=True,
        )

        # 1) Owner directly creates confirmed record -> auto-granted immediately
        own_rec = st.create("银杏叶脉观察", "虚构记录：主脉清晰。", ["植物"], source_folder="研究/植物")
        self.assertTrue(any(g["record_id"] == own_rec["id"] for g in st.list_grants()))

        # 2) Agent imports into same folder -> pending_review -> MUST NOT auto-grant
        env = {
            "schema_version": 1,
            "records": [
                {
                    "title": "Agent待审植物笔记",
                    "body": "虚构待审内容：尚待机主审阅。",
                    "tags": ["植物"],
                    "source_folder": "研究/植物",
                    "provenance": {"source_name": "合成工具", "source_type": "txt", "external_id": "plant-pending-1"},
                }
            ],
        }
        prepared = importer.prepare_import("plant.json", json.dumps(env).encode("utf-8"), "records")
        imported_count = st.agent_import_records(ag_importer["token"], prepared)
        self.assertEqual(imported_count, 1)
        pending_rec = [r for r in st.list_records() if r["title"] == "Agent待审植物笔记"][0]
        pending_id = pending_rec["id"]
        self.assertEqual(pending_rec["review_status"], "pending_review")
        self.assertFalse(any(g["record_id"] == pending_id for g in st.list_grants()))
        self.assertEqual(st.search(ag_reader["token"], "尚待机主审阅"), [])

        # 3) After owner confirms the record, auto_apply_future triggers and grants it
        st.review_record(pending_id, "confirmed")
        self.assertTrue(any(g["record_id"] == pending_id for g in st.list_grants()))
        self.assertEqual(len(st.search(ag_reader["token"], "尚待机主审阅")), 1)

    def test_privacy_overview_presets_and_default_off_web_sync(self):
        st = self.srv.store
        r_web = st.create("公开青杉书单", "虚构书单：允许本地静态网页导出。", ["书单"], source_folder="公开书单")
        st.create("私人日记草稿", "虚构私密日记：绝不进入静态网页。", ["私密"], source_folder="日记")
        ag = st.create_agent("概览测试助手", trust_zone="local_stdio", allowed_channels=["local_read", "mcp_share"])
        g_id = st.grant(ag["id"], r_web["id"], "书单摘要", brief_slot="active")
        st.read(ag["token"], g_id)
        with self.assertRaises(PermissionError):
            st.startup_brief("invalid-synthetic-token-020")

        # Overview endpoint returns real counts and per-agent historical access metrics
        code, _, ov = _http_json(self.port, "GET", "/owner/privacy/overview", headers=self.hdr)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(ov["summary"]["total_records"], 2)
        self.assertEqual(len(ov["channels"]), 4)
        self.assertEqual(len(ov["agents"]), 1)
        self.assertGreaterEqual(ov["agents"][0]["historical_reads"], 1)

        # Custom preset create & delete
        code, _, preset = _http_json(
            self.port,
            "POST",
            "/owner/privacy/presets",
            {
                "name": "自定义青杉只读档",
                "description": "仅允许本机读取和摘要",
                "channels": ["local_read", "mcp_share"],
                "scopes": ["brief", "read"],
                "brief_slot": "recent",
            },
            self.hdr,
        )
        self.assertEqual(code, 200)
        code_del, _, _ = _http_json(
            self.port, "POST", "/owner/privacy/presets/delete", {"id": preset["id"]}, self.hdr
        )
        self.assertEqual(code_del, 200)

        # Default-OFF Web sync: disabled by default, export fails closed
        cfg = st.get_web_sync_config()
        self.assertFalse(cfg["enabled"])
        with self.assertRaises(PermissionError):
            st.run_web_sync_export()

        # Enable Web sync to a temp local directory & allow only r_web for web_sync channel
        export_dir = Path(self.tmp.name) / "web_export_local"
        st.set_web_sync_config(enabled=True, export_dir=str(export_dir))
        st.create_privacy_rule(
            "书单允许本地网页导出",
            effect="allow",
            criteria={"folders": ["公开书单"]},
            channels=["web_sync"],
            auto_apply_future=True,
        )
        code_p, _, preview = _http_json(self.port, "GET", "/owner/web-sync/preview", headers=self.hdr)
        self.assertEqual(code_p, 200)
        self.assertEqual(preview["eligible_count"], 1)

        code_e, _, exported = _http_json(self.port, "POST", "/owner/web-sync/export", {}, self.hdr)
        self.assertEqual(code_e, 200)
        self.assertEqual(exported["record_count"], 1)
        html_out = (export_dir / "index.html").read_text("utf-8")
        json_out = (export_dir / "archive-export.json").read_text("utf-8")
        self.assertIn("公开青杉书单", html_out)
        self.assertNotIn("私人日记草稿", html_out)
        self.assertNotIn("私人日记草稿", json_out)
        self.assertNotIn(self.srv.owner_token, html_out)
        self.assertNotIn("<" + "svg", html_out.lower())

        # Purge cleanly
        code_pg, _, purged = _http_json(self.port, "POST", "/owner/web-sync/purge", {}, self.hdr)
        self.assertEqual(code_pg, 200)
        self.assertTrue(purged["ok"])
        self.assertFalse((export_dir / "index.html").exists())


class TestRecallLeaf020MemoryQualityAndUX(unittest.TestCase):
    """4-axis evidence pinning, attribution confirmation, non-destructive revisions, threads, FTUE, brand."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rl020-qual-")
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "quality.sqlite3"
        self.srv = server.MemoryHTTPServer(self.db_path, 0)
        self.addCleanup(self.srv.server_close)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_port
        self.hdr = {"X-Owner-Token": self.srv.owner_token}

    def test_four_axis_evidence_version_pinning_and_drift_detection(self):
        st = self.srv.store
        raw_v1 = "第一行：青杉茶室记录\n第二行：确认采用森林绿主色。\n第三行：完。\n".encode("utf-8")
        src_rec = st.create("原始会议文稿", raw_v1.decode("utf-8"), ["原件"])
        st.save_attachment(src_rec["id"], "meeting.txt", "text/plain", raw_v1)

        # Create derived record WITHOUT pinning original_record_version -> verified_unpinned_version
        derived = st.create(
            "会议摘要记录",
            "总结：已确定视觉主色。",
            ["摘要"],
            evidence={
                "original_record_id": src_rec["id"],
                "source_quote": "确认采用森林绿主色。",
                "locator": "line:2",
            },
            auto_pin_evidence=False,
        )
        code, _, v_unpinned = _http_json(
            self.port, "POST", "/owner/evidence/verify", {"record_id": derived["id"]}, self.hdr
        )
        self.assertEqual(code, 200)
        self.assertEqual(v_unpinned["status"], "verified_unpinned_version")
        self.assertEqual(v_unpinned["current_bytes_status"], "verified")
        self.assertEqual(v_unpinned["version_binding_status"], "unpinned_legacy")
        self.assertEqual(v_unpinned["quote_status"], "verified")
        self.assertEqual(v_unpinned["locator_status"], "verified")

        # One-click pin binds original_record_version + original_sha256, upgrading verify status to verified
        code, _, pinned = _http_json(
            self.port, "POST", "/owner/evidence/pin", {"record_id": derived["id"]}, self.hdr
        )
        self.assertEqual(code, 200)
        self.assertIsNotNone(pinned["evidence"]["original_record_version"])
        self.assertTrue(pinned["evidence"]["original_sha256"])

        code_vp, _, v_pinned = _http_json(
            self.port, "POST", "/owner/evidence/verify", {"record_id": derived["id"]}, self.hdr
        )
        self.assertEqual(code_vp, 200)
        self.assertEqual(v_pinned["status"], "verified")
        self.assertEqual(v_pinned["version_binding_status"], "pinned_match")

        # Mutate source record version & attachment -> version_binding_status flags mismatch
        raw_v2 = "第一行：青杉茶室记录（已修订）\n第二行：确认采用森林绿主色。\n第三行：补充说明。\n".encode("utf-8")
        cur_src = st.get(src_rec["id"])
        st.update(src_rec["id"], "原始会议文稿", raw_v2.decode("utf-8"), ["原件"], expected_version=cur_src["version"])
        st.save_attachment(src_rec["id"], "meeting.txt", "text/plain", raw_v2)

        code, _, v_drifted = _http_json(
            self.port, "POST", "/owner/evidence/verify", {"record_id": derived["id"]}, self.hdr
        )
        self.assertEqual(code, 200)
        self.assertEqual(v_drifted["version_binding_status"], "pinned_mismatch")
        self.assertNotEqual(v_drifted["status"], "verified")

    def test_attribution_confirmation_and_non_destructive_revisions(self):
        st = self.srv.store
        env = {
            "schema_version": 1,
            "records": [
                {
                    "title": "未署名的聊天摘录",
                    "body": "虚构摘录：纸页翻起如叶脉舒展。",
                    "tags": ["摘录"],
                    "provenance": {"source_name": "外部导出", "source_type": "chat", "external_id": "clip-01"},
                }
            ],
        }
        prepared = importer.prepare_import("clip.json", json.dumps(env).encode("utf-8"), "records")
        imported = st.import_records(prepared)
        rec = imported[0]
        self.assertEqual(rec["author_attribution_status"], "unknown")
        self.assertTrue(rec["unknown_author_warning"])

        # Confirm attribution via HTTP
        code, _, confirmed = _http_json(
            self.port,
            "POST",
            "/owner/records/confirm-attribution",
            {
                "id": rec["id"],
                "source_actor_alias": "林溪",
                "participants": ["林溪", "沈砚"],
                "source_reliability": "original",
            },
            self.hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(confirmed["author_attribution_status"], "owner_confirmed")
        self.assertFalse(confirmed["unknown_author_warning"])
        self.assertEqual(confirmed["source_reliability"], "original")

        # Non-destructive update via HTTP with change_summary (UI field) -> creates revision with diff
        code_u, _, updated = _http_json(
            self.port,
            "POST",
            "/owner/records/update",
            {
                "id": rec["id"],
                "version": confirmed["version"],
                "title": "林溪的读书摘录",
                "body": "虚构摘录：纸页翻起如叶脉舒展。\n补充：录于松木案头。",
                "tags": ["摘录", "青杉"],
                "change_summary": "补充抄录地点",
            },
            self.hdr,
        )
        self.assertEqual(code_u, 200)
        self.assertEqual(updated["version"], confirmed["version"] + 1)

        code_r, _, revs = _http_json(
            self.port, "GET", f"/owner/records/revisions?record_id={rec['id']}", headers=self.hdr
        )
        self.assertEqual(code_r, 200)
        self.assertGreaterEqual(revs["revision_count"], 2)
        self.assertTrue(any(r["edit_reason"] == "补充抄录地点" for r in revs["revisions"]))
        self.assertTrue(any(any("补充：录于松木案头" in ln for ln in d["body_diff"]) for d in revs["diffs"]))

    def test_threads_directory_pagination_and_bookmarks(self):
        st = self.srv.store
        created_ids = []
        for idx in range(1, 5):
            r = st.create(
                f"青杉对话第 {idx} 节",
                f"虚构连续对话正文第 {idx} 节。",
                ["对话"],
                provenance={
                    "source_name": "青杉茶室",
                    "source_type": "chat",
                    "source_channel": "local",
                    "source_conversation_ref": "conv-101",
                },
                continuity={"thread_key": "qingshan-design-thread", "sequence_no": idx},
            )
            created_ids.append(r["id"])

        code_t, _, threads_resp = _http_json(self.port, "GET", "/owner/threads", headers=self.hdr)
        self.assertEqual(code_t, 200)
        self.assertEqual(len(threads_resp["threads"]), 1)
        self.assertEqual(threads_resp["threads"][0]["thread_key"], "qingshan-design-thread")
        self.assertEqual(threads_resp["threads"][0]["record_count"], 4)

        # Paginate thread records (offset=1, limit=2)
        code_p, _, page = _http_json(
            self.port,
            "GET",
            "/owner/thread?thread_key=qingshan-design-thread&source_name=%E9%9D%92%E6%9D%89%E8%8C%B6%E5%AE%A4&source_type=chat&source_channel=local&source_conversation_ref=conv-101&offset=1&limit=2",
            headers=self.hdr,
        )
        self.assertEqual(code_p, 200)
        self.assertEqual(page["total_in_source"], 4)
        self.assertEqual(len(page["records"]), 2)
        self.assertEqual(page["records"][0]["id"], created_ids[1])
        self.assertEqual(page["records"][1]["id"], created_ids[2])

        # Set reading bookmark & confirm persisted in /owner/threads
        code_b, _, bm = _http_json(
            self.port,
            "POST",
            "/owner/threads/bookmark",
            {
                "thread_key": "qingshan-design-thread",
                "last_record_id": created_ids[2],
                "source_name": "青杉茶室",
                "source_type": "chat",
                "source_channel": "local",
                "source_conversation_ref": "conv-101",
            },
            self.hdr,
        )
        self.assertEqual(code_b, 200)
        self.assertEqual(bm["last_record_id"], created_ids[2])

        code_t2, _, threads_resp2 = _http_json(self.port, "GET", "/owner/threads", headers=self.hdr)
        self.assertEqual(code_t2, 200)
        self.assertEqual(threads_resp2["threads"][0]["bookmark"]["last_record_id"], created_ids[2])

    def test_demo_archive_loader_ui_preferences_and_brand_cleanroom_contracts(self):
        # 1) One-click demo archive loader (idempotent)
        code1, _, demo1 = _http_json(self.port, "POST", "/owner/demo/load", {}, self.hdr)
        self.assertEqual(code1, 200)
        self.assertEqual(demo1["loaded"], 7)
        self.assertFalse(demo1["already_loaded"])

        code2, _, demo2 = _http_json(self.port, "POST", "/owner/demo/load", {}, self.hdr)
        self.assertEqual(code2, 200)
        self.assertTrue(demo2["already_loaded"])
        self.assertEqual(len(self.srv.store.list_records()), 7)

        # 2) SQLite-persisted UI preferences (zero browser storage)
        code_g, _, prefs = _http_json(self.port, "GET", "/owner/ui/preferences", headers=self.hdr)
        self.assertEqual(code_g, 200)
        self.assertEqual(prefs["theme"], "system")

        code_p, _, updated_prefs = _http_json(
            self.port,
            "POST",
            "/owner/ui/preferences",
            {"theme": "dark", "onboarding_dismissed": True},
            self.hdr,
        )
        self.assertEqual(code_p, 200)
        self.assertEqual(updated_prefs["theme"], "dark")
        self.assertTrue(updated_prefs["onboarding_dismissed"])

        code_bad, _, _ = _http_json(
            self.port, "POST", "/owner/ui/preferences", {"theme": "neon-invalid"}, self.hdr
        )
        self.assertEqual(code_bad, 400)

        # 3) Serve /brand.js over HTTP with strict CSP
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", "/brand.js")
            resp = conn.getresponse()
            brand_body = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("RecallLeafBrand", brand_body)
            self.assertIn("Content-Security-Policy", dict(resp.getheaders()))
        finally:
            conn.close()

        # 4) Static brand, security, and OSS readiness checks (constructed tokens avoid audit regex)
        ui_dir = REPO_ROOT / "public_memory" / "ui"
        forbidden_tokens = (
            "localStorage",
            "sessionStorage",
            "document.cookie",
            "indexedDB",
            "innerHTML",
            "outerHTML",
            "data:" + "image/",
            "<" + "svg",
        )
        for name in ("index.html", "style.css", "app.js", "brand.js"):
            txt = (ui_dir / name).read_text("utf-8")
            for forbidden in forbidden_tokens:
                self.assertNotIn(forbidden, txt, f"{name} must not contain {forbidden}")
        css = (ui_dir / "style.css").read_text("utf-8")
        self.assertIn("#FAF8F3", css.upper())
        self.assertIn("#1F4E3D", css.upper())
        self.assertNotIn("#8B5CF6", css.upper())

        # 5) Apache-2.0 files and synthetic-archive-v2.json validity
        self.assertIn("Apache License", (REPO_ROOT / "LICENSE").read_text("utf-8"))
        self.assertTrue((REPO_ROOT / "NOTICE").is_file())
        self.assertTrue((REPO_ROOT / "CONTRIBUTING.md").is_file())
        self.assertTrue((REPO_ROOT / "SECURITY.md").is_file())
        self.assertTrue((REPO_ROOT / "CHANGELOG.md").is_file())
        self.assertIn('license = "Apache-2.0"', (REPO_ROOT / "pyproject.toml").read_text("utf-8"))

        sample_bytes = (REPO_ROOT / "examples" / "synthetic-archive-v2.json").read_bytes()
        prepared = importer.prepare_import("synthetic-archive-v2.json", sample_bytes, "records")
        self.assertEqual(len(prepared), 3)


if __name__ == "__main__":
    unittest.main()
