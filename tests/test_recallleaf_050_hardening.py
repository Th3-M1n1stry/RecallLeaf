"""RecallLeaf 0.5.0 hardening, scaling, privacy, and cross-platform regression suite.

All test fixtures are 100% synthetic/fictional ("青杉手账" / 林澄 / 阿禾 / 砚青).
"""
from __future__ import annotations

import http.client
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import public_memory
import recallleaf
from public_memory import desktop, desktop_tray, gateway, mcp, mcp_http, server
from public_memory.store import MemoryStore, SCHEMA_VERSION


REPO_ROOT = Path(__file__).resolve().parent.parent


def _http_json(port: int, method: str, path: str, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = dict(headers or {})
    payload = None
    if body is not None:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    try:
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8")
        return resp.status, (json.loads(raw) if raw else {})
    finally:
        conn.close()


class TestRecallLeaf050IndexesAndScaling(unittest.TestCase):
    """Verify zero-migration SCHEMA_VERSION=8 secondary indexes, EXPLAIN plans, and N+1 parity."""

    def test_secondary_indexes_journal_mode_and_explain_plan(self):
        with tempfile.TemporaryDirectory(prefix="recallleaf-050-idx-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            store = MemoryStore(db_path)
            with store._connect() as db:
                uv = db.execute("PRAGMA user_version").fetchone()[0]
                jm = db.execute("PRAGMA journal_mode").fetchone()[0]
                idx_names = {
                    r[0]
                    for r in db.execute(
                        "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
                    ).fetchall()
                }
                plan_thread = " ".join(
                    str(r[3])
                    for r in db.execute(
                        "EXPLAIN QUERY PLAN SELECT * FROM records WHERE thread_key=? ORDER BY sequence_no ASC",
                        ("t-demo",),
                    ).fetchall()
                )
                plan_review = " ".join(
                    str(r[3])
                    for r in db.execute(
                        "EXPLAIN QUERY PLAN SELECT id FROM records WHERE review_status='pending_review'"
                    ).fetchall()
                )
            self.assertEqual(uv, 8)
            self.assertEqual(SCHEMA_VERSION, 8)
            self.assertEqual(jm.lower(), "delete")
            for expected in (
                "idx_records_thread_seq",
                "idx_records_review_updated",
                "idx_records_folder",
                "idx_grants_agent_created",
                "idx_grants_agent_brief",
                "idx_grants_record_id",
                "idx_overrides_record_id",
                "idx_note_grants_reader",
                "idx_agent_notes_author",
                "idx_audit_agent_seq",
            ):
                self.assertIn(expected, idx_names)
            self.assertIn("idx_records_thread_seq", plan_thread)
            self.assertIn("idx_records_review_updated", plan_review)

    def test_v040_database_upgrades_indexes_losslessly(self):
        with tempfile.TemporaryDirectory(prefix="recallleaf-050-compat-") as tmp:
            db_path = Path(tmp) / "v040.sqlite3"
            s1 = MemoryStore(db_path)
            rec = s1.create("青杉旧库记录", "验证 0.4.0 数据库在 0.5.0 中无缝补建二级索引。", tags=["兼容"])

            # Simulate a v0.4.0-beta DB that lacks the 0.5.0 secondary indexes
            raw = sqlite3.connect(db_path)
            try:
                for row in raw.execute(
                    "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
                ).fetchall():
                    raw.execute(f"DROP INDEX {row[0]}")
                raw.commit()
                before = raw.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
                ).fetchone()[0]
                self.assertEqual(before, 0)
            finally:
                raw.close()

            s2 = MemoryStore(db_path)
            with s2._connect() as db:
                after = db.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
                ).fetchone()[0]
                uv = db.execute("PRAGMA user_version").fetchone()[0]
            self.assertGreaterEqual(after, 10)
            self.assertEqual(uv, 8)
            loaded = s2.list_records()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["id"], rec["id"])
            self.assertEqual(loaded[0]["title"], "青杉旧库记录")

    def test_protection_parity_with_query_tag_folder_and_override_rules(self):
        with tempfile.TemporaryDirectory(prefix="recallleaf-050-prot-") as tmp:
            store = MemoryStore(Path(tmp) / "memory.sqlite3")
            r_secret_body = store.create(
                "青杉书桌备忘",
                "正文里包含隐藏暗号「松烟秘记」供关键词规则拦截测试。",
                tags=["日常"],
                source_folder="青杉手账",
            )
            r_normal = store.create(
                "青杉排版偏好",
                "普通偏好的排版风格说明：温暖纸面、森林绿点缀。",
                tags=["偏好"],
                source_folder="青杉手账",
            )
            r_explicit_deny = store.create(
                "青杉单条拒访特例",
                "正文完全普通，但机主设置了单条 explicit_deny 例外。",
                tags=["日常"],
                source_folder="青杉手账",
            )
            agent = store.create_agent("青杉本地助手", trust_zone="local_stdio")
            for rec, ex in (
                (r_secret_body, "摘要一：书桌备忘"),
                (r_normal, "摘要二：温暖纸面排版偏好"),
                (r_explicit_deny, "摘要三：单条显式拒访特例"),
            ):
                store.grant(
                    agent["id"],
                    rec["id"],
                    ex,
                    expected_version=rec["version"],
                    brief_slot="preferences",
                    brief_priority=50,
                )

            # Deny rule using `query` criteria matching text only inside r.body
            store.create_privacy_rule(
                "拦截松烟秘记",
                effect="deny",
                agent_id=agent["id"],
                criteria={"query": "松烟秘记"},
                channels=["local_read", "mcp_share"],
            )
            # Single-record explicit_deny override on r_explicit_deny (Tier 1)
            store.set_record_privacy_override(
                r_explicit_deny["id"],
                "explicit_deny",
                agent_id=agent["id"],
                reason="测试单条显式拒访",
            )

            # Verify search(), read(token, grant_id), startup_brief(), and preview_agent_search() all match identically
            search_res = store.search(agent["token"], "摘要", limit=20)
            search_excerpts = {x["excerpt"] for x in search_res}
            self.assertNotIn("摘要一：书桌备忘", search_excerpts)
            self.assertIn("摘要二：温暖纸面排版偏好", search_excerpts)
            self.assertNotIn("摘要三：单条显式拒访特例", search_excerpts)

            all_agent_grants = [g for g in store.list_grants() if g["agent_id"] == agent["id"]]
            read_excerpts = set()
            for g in all_agent_grants:
                item = store.read(agent["token"], g["id"])
                if item is not None:
                    read_excerpts.add(item["excerpt"])
            self.assertEqual(read_excerpts, search_excerpts)

            brief_res = store.startup_brief(agent["token"])
            brief_excerpts = {x["excerpt"] for x in brief_res["sections"]["preferences"]}
            self.assertEqual(brief_excerpts, search_excerpts)

            preview_res = store.preview_agent_search(agent["id"], "摘要", limit=20)
            preview_excerpts = {x["excerpt"] for x in preview_res["results"]}
            self.assertEqual(preview_excerpts, search_excerpts)

            # quick_counts() matches privacy_overview() summary
            qc = store.quick_counts()
            ov = store.privacy_overview()["summary"]
            self.assertEqual(qc["record_count"], ov["total_records"])
            self.assertEqual(qc["active_agent_count"], ov["active_agents"])
            self.assertEqual(qc["grant_count"], ov["active_grants"])
            self.assertEqual(qc["paused"], ov["kill_switch_paused"])


class TestRecallLeaf050SecurityAndHandoff(unittest.TestCase):
    """Verify launch tickets, note channel enforcement, and 5-tier + note Switch-AI handoff."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="recallleaf-050-srv-")
        self.db_path = Path(self._tmp.name) / "memory.sqlite3"
        self.srv = server.MemoryHTTPServer(self.db_path, 0)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.owner_hdr = {"X-Owner-Token": self.srv.owner_token}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=3)
        self._tmp.cleanup()

    def test_launch_ticket_single_use_ttl_and_audit(self):
        desktop_url = self.srv.launch_url(desktop=True)
        web_url = self.srv.launch_url(desktop=False)
        self.assertIn("?desktop=1#ticket=", desktop_url)
        self.assertIn("/#ticket=", web_url)
        self.assertNotIn(self.srv.owner_token, desktop_url)
        self.assertNotIn(self.srv.owner_token, web_url)

        ticket = desktop_url.split("#ticket=", 1)[1]
        origin_hdr = {"Origin": f"http://127.0.0.1:{self.port}"}

        # Foreign origin is rejected
        code_bad_origin, _ = _http_json(
            self.port,
            "POST",
            "/owner/session/redeem",
            {"ticket": ticket},
            headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(code_bad_origin, 403)

        # Valid single-use redemption succeeds once
        code_ok, data_ok = _http_json(
            self.port, "POST", "/owner/session/redeem", {"ticket": ticket}, headers=origin_hdr
        )
        self.assertEqual(code_ok, 200)
        self.assertEqual(data_ok["owner_token"], self.srv.owner_token)

        # Replay of same ticket fails 403
        code_replay, _ = _http_json(
            self.port, "POST", "/owner/session/redeem", {"ticket": ticket}, headers=origin_hdr
        )
        self.assertEqual(code_replay, 403)

        # Expired ticket fails 403 (issue_launch_ticket clamps TTL >= 5s; backdate expiry directly)
        exp_ticket = self.srv.issue_launch_ticket()
        with self.srv._ticket_lock:
            self.srv._launch_tickets[exp_ticket] = time.monotonic() - 1.0
        code_exp, _ = _http_json(
            self.port, "POST", "/owner/session/redeem", {"ticket": exp_ticket}, headers=origin_hdr
        )
        self.assertEqual(code_exp, 403)

        # Verify persistent audit events recorded
        audits = self.srv.store.audit_log(limit=30)
        redeem_events = [a for a in audits if a["action"] == "owner.session.redeem"]
        outcomes = {a["outcome"] for a in redeem_events}
        self.assertIn("ok", outcomes)
        self.assertIn("denied", outcomes)

    def test_note_channel_enforcement_across_local_mcp_and_gateway(self):
        # Create local agent restricted ONLY to local_read (no mcp_share, no cloud_analysis)
        author = self.srv.store.create_agent(
            "本地手记作者",
            trust_zone="local_stdio",
            allowed_channels=["local_read"],
        )
        self.srv.store.set_notes_permission(author["id"], True)
        note = self.srv.store.agent_write_note(
            author["token"],
            "handoff",
            "青杉工作交接",
            "仅限本机通道读取的虚构交接手记。",
        )

        # 1. Local API (/v1/notes and /v1/notes/item/...) succeeds for local_read
        code_list, body_list = _http_json(
            self.port,
            "GET",
            "/v1/notes",
            headers={"Authorization": f"Bearer {author['token']}"},
        )
        self.assertEqual(code_list, 200)
        self.assertEqual(len(body_list["notes"]), 1)

        code_read, body_read = _http_json(
            self.port,
            "GET",
            f"/v1/notes/item/{note['id']}",
            headers={"Authorization": f"Bearer {author['token']}"},
        )
        self.assertEqual(code_read, 200)
        self.assertEqual(body_read["id"], note["id"])

        # 2. MCP HTTP (via_mcp=True -> mcp_share) is denied with channel_denied for both note_list & note_read
        status_mcp, body_mcp, _ = mcp_http.handle_mcp_http_request(
            self.srv.store,
            author["token"],
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "note_list", "arguments": {}},
            },
            via_remote=False,
        )
        self.assertEqual(status_mcp, 200)
        self.assertTrue(body_mcp["result"].get("isError"))

        status_mcp_read, body_mcp_read, _ = mcp_http.handle_mcp_http_request(
            self.srv.store,
            author["token"],
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {"name": "note_read", "arguments": {"id": note["id"]}},
            },
            via_remote=False,
        )
        self.assertEqual(status_mcp_read, 200)
        self.assertTrue(body_mcp_read["result"].get("isError"))

        # 3. Cloud remote agent without cloud_analysis channel denied via gateway + server_close()
        cloud_ag = self.srv.store.create_agent(
            "云端受限助手",
            trust_zone="cloud_remote",
            allowed_channels=["local_read"],
        )
        self.srv.store.grant_note(
            cloud_ag["id"],
            note["id"],
            "经机主复核的交接手记摘要",
            expected_version=note["version"],
        )
        gw = gateway.CloudAgentGatewayServer(
            self.db_path,
            host="127.0.0.1",
            port=0,
            allowed_hosts=("127.0.0.1", "localhost"),
        )
        gw_port = gw.server_address[1]
        gw_thread = threading.Thread(target=gw.serve_forever, daemon=True)
        gw_thread.start()
        try:
            code_gw_list, _ = _http_json(
                gw_port,
                "GET",
                "/v1/notes",
                headers={"Authorization": f"Bearer {cloud_ag['token']}"},
            )
            self.assertEqual(code_gw_list, 403)
            code_gw_read, _ = _http_json(
                gw_port,
                "GET",
                f"/v1/notes/item/{note['id']}",
                headers={"Authorization": f"Bearer {cloud_ag['token']}"},
            )
            self.assertEqual(code_gw_read, 403)
        finally:
            gw.shutdown()
            gw.server_close()
            gw_thread.join(timeout=3)

        audits = self.srv.store.audit_log(limit=50)
        self.assertTrue(
            any(a["action"] == "agent.note.list" and a["outcome"] == "channel_denied" for a in audits)
        )
        self.assertTrue(
            any(a["action"] == "agent.note.read" and a["outcome"] == "channel_denied" for a in audits)
        )

    def test_switch_ai_handoff_enforces_5tier_rules_and_optional_notes(self):
        r_cloud_blocked = self.srv.store.create(
            "青杉私密财务笔记",
            "仅限本机阅读，禁止进入云端分析通道。",
            tags=["财务"],
            source_folder="私密文件夹",
        )
        r_cloud_ok = self.srv.store.create(
            "青杉公开写作偏好",
            "喜欢简洁克制的自然纸面排版。",
            tags=["写作"],
            source_folder="公开笔记",
        )
        src = self.srv.store.create_agent("旧本机助手", trust_zone="local_stdio")
        dst = self.srv.store.create_agent(
            "新云端助手",
            trust_zone="cloud_remote",
            allowed_channels=["cloud_analysis"],
        )
        third = self.srv.store.create_agent("第三位作者助手", trust_zone="local_stdio")

        self.srv.store.grant(
            src["id"], r_cloud_blocked["id"], "财务摘要", expected_version=r_cloud_blocked["version"]
        )
        self.srv.store.grant(
            src["id"],
            r_cloud_ok["id"],
            "写作偏好摘要",
            expected_version=r_cloud_ok["version"],
            brief_slot="preferences",
        )

        # Deny rule blocking folder="私密文件夹" on cloud_analysis channel
        self.srv.store.create_privacy_rule(
            "私密文件夹禁云端",
            effect="deny",
            agent_id=None,
            criteria={"folders": ["私密文件夹"]},
            channels=["cloud_analysis"],
        )

        # Notes: 1) src-authored handoff note, 2) src-authored non-handoff note, 3) note granted to src by third
        self.srv.store.set_notes_permission(src["id"], True)
        self.srv.store.set_notes_permission(third["id"], True)
        n_handoff = self.srv.store.agent_write_note(
            src["token"], "handoff", "给下一位助手的交接备忘", "林澄偏好先给结论再给细节。"
        )
        self.srv.store.agent_write_note(
            src["token"], "reflection", "个人内部反思", "不应当在交接中自动复制的非交接手记。"
        )
        n_third = self.srv.store.agent_write_note(
            third["token"], "suggestion", "第三方提醒", "记住提醒林澄备份快照。"
        )
        self.srv.store.grant_note(
            src["id"],
            n_third["id"],
            "第三方提醒摘要",
            expected_version=n_third["version"],
            include_in_brief=True,
        )

        # Preview with include_notes=True
        code_p, prev = _http_json(
            self.port,
            "POST",
            "/owner/agents/handoff-grants",
            {
                "source_agent_id": src["id"],
                "target_agent_id": dst["id"],
                "include_notes": True,
                "dry_run": True,
            },
            headers=self.owner_hdr,
        )
        self.assertEqual(code_p, 200)
        self.assertEqual(prev["created_count"], 1)
        self.assertEqual(prev["skipped_count"], 1)
        self.assertEqual(prev["skipped_protected_count"], 1)
        self.assertEqual(prev["eligible_note_count"], 2)
        self.assertTrue(prev["preview_id"])

        # Applying with mismatched include_notes=False must fail (stale preview_id)
        code_mismatch, _ = _http_json(
            self.port,
            "POST",
            "/owner/agents/handoff-grants",
            {
                "source_agent_id": src["id"],
                "target_agent_id": dst["id"],
                "include_notes": False,
                "dry_run": False,
                "preview_id": prev["preview_id"],
            },
            headers=self.owner_hdr,
        )
        self.assertIn(code_mismatch, (400, 409))

        # Apply with matching include_notes=True and preview_id succeeds
        code_a, applied = _http_json(
            self.port,
            "POST",
            "/owner/agents/handoff-grants",
            {
                "source_agent_id": src["id"],
                "target_agent_id": dst["id"],
                "include_notes": True,
                "dry_run": False,
                "preview_id": prev["preview_id"],
            },
            headers=self.owner_hdr,
        )
        self.assertEqual(code_a, 200)
        self.assertEqual(applied["created_count"], 1)
        self.assertEqual(applied["copied_note_count"], 2)

        # Verify dst only received r_cloud_ok grant and the 2 allowed handoff notes (NOT the reflection note)
        dst_grants = [g for g in self.srv.store.list_grants() if g["agent_id"] == dst["id"]]
        self.assertEqual(len(dst_grants), 1)
        self.assertEqual(dst_grants[0]["record_id"], r_cloud_ok["id"])

        dst_note_grants = [ng for ng in self.srv.store.list_note_grants() if ng["reader_agent_id"] == dst["id"]]
        self.assertEqual({ng["note_id"] for ng in dst_note_grants}, {n_handoff["id"], n_third["id"]})


class TestRecallLeaf050ThreadReaderAndProbe(unittest.TestCase):
    """Verify whole-thread search, bookmark jump, cross-source pagination, and MCP --probe."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="recallleaf-050-thr-")
        self.db_path = Path(self._tmp.name) / "memory.sqlite3"
        self.srv = server.MemoryHTTPServer(self.db_path, 0)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.owner_hdr = {"X-Owner-Token": self.srv.owner_token}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=3)
        self._tmp.cleanup()

    def test_whole_thread_search_bookmark_jump_and_source_pagination(self):
        # Create 45 records in Source A and 10 records in Source B with the same thread_key
        src_a_recs = []
        for i in range(1, 46):
            body = f"青杉长会话来源A 第 {i} 段内容。" + (" 关键坐标：秋分茶会" if i in (3, 42) else "")
            r = self.srv.store.create(
                f"来源A-第{i}段",
                body,
                continuity={"thread_key": "long-autumn", "sequence_no": i},
                provenance={
                    "source_name": "源A导出",
                    "source_type": "chat",
                    "source_channel": "app_a",
                    "source_conversation_ref": "conv-a",
                },
            )
            src_a_recs.append(r)

        for i in range(1, 11):
            self.srv.store.create(
                f"来源B-第{i}段",
                f"青杉长会话来源B 第 {i} 段内容。",
                continuity={"thread_key": "long-autumn", "sequence_no": i},
                provenance={
                    "source_name": "源B导出",
                    "source_type": "chat",
                    "source_channel": "app_b",
                    "source_conversation_ref": "conv-b",
                },
            )

        # Save bookmark at record #36 (0-based index 35 -> page 2, offset 20 for limit 20)
        bm_rec = src_a_recs[35]
        self.srv.store.set_thread_bookmark(
            "long-autumn",
            bm_rec["id"],
            source_name="源A导出",
            source_type="chat",
            source_channel="app_a",
            source_conversation_ref="conv-a",
        )

        # 1. jump_to_bookmark=1 automatically returns page starting at offset 20 with record #36
        code_bm, data_bm = _http_json(
            self.port,
            "GET",
            "/owner/thread?thread_key=long-autumn&source_name=%E6%BA%90A%E5%AF%BC%E5%87%BA"
            "&source_type=chat&source_channel=app_a&source_conversation_ref=conv-a"
            "&limit=20&jump_to_bookmark=1",
            headers=self.owner_hdr,
        )
        self.assertEqual(code_bm, 200)
        self.assertEqual(data_bm["offset"], 20)
        self.assertEqual(data_bm["bookmark_index"], 35)
        self.assertEqual(data_bm["total_in_source"], 45)
        self.assertEqual(data_bm["matched_count"], 45)
        self.assertIn(bm_rec["id"], {r["id"] for r in data_bm["records"]})

        # 2. Whole-thread search finds turns #3 and #42 across pages
        code_q, data_q = _http_json(
            self.port,
            "GET",
            "/owner/thread?thread_key=long-autumn&source_name=%E6%BA%90A%E5%AF%BC%E5%87%BA"
            "&source_type=chat&source_channel=app_a&source_conversation_ref=conv-a"
            "&limit=20&q=%E7%A7%8B%E5%88%86%E8%8C%B6%E4%BC%9A",
            headers=self.owner_hdr,
        )
        self.assertEqual(code_q, 200)
        self.assertEqual(data_q["total_in_source"], 45)
        self.assertEqual(data_q["matched_count"], 2)
        self.assertEqual([r["title"] for r in data_q["records"]], ["来源A-第3段", "来源A-第42段"])

        # 3. Cross-source pagination denominator for Source B must be 10, NOT 55
        code_b, data_b = _http_json(
            self.port,
            "GET",
            "/owner/thread?thread_key=long-autumn&source_name=%E6%BA%90B%E5%AF%BC%E5%87%BA"
            "&source_type=chat&source_channel=app_b&source_conversation_ref=conv-b"
            "&limit=20",
            headers=self.owner_hdr,
        )
        self.assertEqual(code_b, 200)
        self.assertEqual(data_b["total_records"], 55)
        self.assertEqual(data_b["total_in_source"], 10)
        self.assertEqual(data_b["matched_count"], 10)

    def test_mcp_live_probe_exit_codes_and_token_redaction(self):
        ag = self.srv.store.create_agent("探活测试助手", trust_zone="local_stdio")
        env_ok = {
            "RECALLLEAF_API_URL": f"http://127.0.0.1:{self.port}",
            "RECALLLEAF_AGENT_TOKEN": ag["token"],
        }
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env_ok, clear=False), redirect_stdout(out), redirect_stderr(err):
            rc_ok = mcp.main(["--probe"])
        self.assertEqual(rc_ok, 0)
        self.assertIn("probe OK:", out.getvalue())
        self.assertNotIn(ag["token"], out.getvalue() + err.getvalue())

        # Kill-switch paused -> exit code 4
        self.srv.store.set_kill_switch(True)
        out2, err2 = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env_ok, clear=False), redirect_stdout(out2), redirect_stderr(err2):
            rc_paused = mcp.main(["--probe"])
        self.assertEqual(rc_paused, 4)
        self.assertNotIn(ag["token"], out2.getvalue() + err2.getvalue())

        # Unreachable loopback port -> exit code 3
        env_dead = {
            "RECALLLEAF_API_URL": "http://127.0.0.1:1",
            "RECALLLEAF_AGENT_TOKEN": ag["token"],
        }
        out3, err3 = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env_dead, clear=False), redirect_stdout(out3), redirect_stderr(err3):
            rc_dead = mcp.main(["--probe"])
        self.assertEqual(rc_dead, 3)
        self.assertNotIn(ag["token"], out3.getvalue() + err3.getvalue())


class TestRecallLeaf050CrossPlatformAndUIInvariants(unittest.TestCase):
    """Verify cross-platform fixes, desktop ticket URLs, and UI clean-room invariants."""

    def test_desktop_session_uses_launch_tickets_and_quick_counts(self):
        with tempfile.TemporaryDirectory(prefix="recallleaf-050-desk-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            sess = desktop.DesktopAppSession(
                db_path,
                port=0,
                window_mode="headless",
                headless_tray=True,
            )
            sess.start_core()
            srv_thread = sess.start_http_thread()
            try:
                self.assertIn("?desktop=1#ticket=", sess.desktop_url)
                self.assertIn("/#ticket=", sess.web_url)
                self.assertNotIn(sess.server.owner_token, sess.desktop_url)
                self.assertNotIn(sess.server.owner_token, sess.web_url)
                snap = sess._status_snapshot()
                self.assertEqual(snap["records"], 0)
                self.assertEqual(snap["grants"], 0)
                self.assertEqual(snap["agents"], 0)
                self.assertFalse(snap["paused"])
            finally:
                sess.stop()
                srv_thread.join(timeout=3)

    def test_bash_launcher_syntax_and_empty_args_under_set_u(self):
        script = REPO_ROOT / "start-recallleaf.sh"
        raw = script.read_bytes()
        self.assertNotIn(b"\r\n", raw, "start-recallleaf.sh must use LF line endings")
        txt = raw.decode("utf-8")
        self.assertIn('${ARGS[@]+"${ARGS[@]}"}', txt)
        if os.name == "nt" or not shutil.which("bash"):
            self.skipTest("POSIX bash runtime unavailable on this platform (static check passed)")
        res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        # Verify Bash 3.2 safe expansion under set -u with empty array
        probe = subprocess.run(
            ["bash", "-c", 'set -euo pipefail; ARGS=(); set -- ${ARGS[@]+"${ARGS[@]}"}; echo $#'],
            capture_output=True,
            text=True,
        )
        self.assertEqual(probe.returncode, 0, probe.stderr)
        self.assertEqual(probe.stdout.strip(), "0")

    def test_macos_pystray_not_blocked_by_linux_display_check(self):
        controller = desktop_tray.TrayController(
            on_open_window=lambda: None,
            on_open_web=lambda: None,
            on_toggle_kill_switch=lambda: False,
            on_create_snapshot=lambda: {},
            on_open_data_folder=lambda: True,
            on_quit=lambda: None,
            status_provider=lambda: {"records": 0, "grants": 0, "agents": 0, "paused": False},
        )
        with mock.patch.object(desktop_tray.sys, "platform", "darwin"):
            with mock.patch.dict(os.environ, {}, clear=True):
                # Without pystray installed it fails cleanly on ImportError, NOT Linux DISPLAY check
                backend = desktop_tray.PystrayTrayBackend(controller)
                started = backend.start()
                self.assertFalse(started)

    def test_050_version_and_ui_cleanroom_invariants(self):
        self.assertEqual(public_memory.__version__, "0.6.1")
        self.assertEqual(recallleaf.__version__, "0.6.1")

        ui_dir = REPO_ROOT / "public_memory" / "ui"
        html = (ui_dir / "index.html").read_text("utf-8")
        js = (ui_dir / "app.js").read_text("utf-8")
        css = (ui_dir / "style.css").read_text("utf-8")

        for blob in (html, js, css):
            self.assertNotIn("innerHTML", blob)
            self.assertNotIn("outerHTML", blob)
            self.assertNotIn("insertAdjacentHTML", blob)
            self.assertNotIn("<svg", blob.lower())
            self.assertNotIn("data:image/", blob.lower())
            self.assertNotIn("localStorage", blob)
            self.assertNotIn("sessionStorage", blob)
            self.assertNotIn("document.cookie", blob)

        for needle in (
            "handoffIncludeNotes",
            "threadWholeSearchBtn",
            "threadClearSearchBtn",
        ):
            self.assertIn(needle, html)

        for needle in (
            "/owner/session/redeem",
            "redeemLaunchTicket",
            "recordPageLimit",
            "jump_to_bookmark=1",
            "include_notes",
            "--probe",
            "optionList(hSrc,activeAgents",
        ):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
