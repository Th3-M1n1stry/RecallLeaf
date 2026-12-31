"""RecallLeaf 0.1.8 closing-revision regression suite (100% fictional fixtures).

Covers all five closing revisions:
1. Cross-Agent import conflict privacy isolation (zero existence/content oracle on
   REST /v1/memory/import, local /mcp memory_import, and Cloud Gateway; owner-only
   conflict audit & /owner/state.source_conflicts; generic 409 only on within-batch
   self-contradictions).
2. Independent sources when source_conversation_ref or source_channel is missing
   (no wildcard merging in /owner/thread or conflict checks; empty query param
   filtering selects only unlabeled sources).
3. Explicit record-level batch confirmation (UI & API never auto-sweep concurrently
   arrived pending_review records; blind all_pending=True without expected_versions
   is rejected with HTTP 400).
4. Windows CLI restore-command quoting/unquoting round-trip (subprocess.list2cmdline
   paired with CRT argv parser) without patching os.name.
5. Lock-handle cleanup ordering & version 0.1.8 invariants.
"""
from __future__ import annotations

import base64
import http.client
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import urlencode

import public_memory
from public_memory import gateway as gateway_mod
from public_memory import importer as importer_mod
from public_memory import server as server_mod
from public_memory import store as store_mod
import recallleaf
from tests.test_recallleaf_017 import _split_cli_command

REPO_ROOT = Path(__file__).resolve().parent.parent


def _http_json(port: int, method: str, path: str, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        req_headers = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req_headers["Content-Type"] = "application/json; charset=utf-8"
            req_headers["Content-Length"] = str(len(payload))
        conn.request(method, path, body=payload, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read()
        parsed = json.loads(raw.decode("utf-8")) if raw else None
        return resp.status, parsed
    finally:
        conn.close()


def _records_b64(records: list[dict]) -> str:
    raw = json.dumps({"schema_version": 1, "records": records}, ensure_ascii=False).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


class TestRecallLeaf018ClosingRevisions(unittest.TestCase):
    """Focused verification for all 0.1.8 closing fixes."""

    def test_cross_agent_import_conflict_zero_oracle_across_rest_mcp_and_gateway(self):
        with tempfile.TemporaryDirectory(prefix="rl018-oracle-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv = server_mod.MemoryHTTPServer(db_path, 0)
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            gw = gateway_mod.CloudAgentGatewayServer(
                db_path,
                "127.0.0.1",
                0,
                resource_url="https://gw.example.test/mcp",
            )
            gt = threading.Thread(target=gw.serve_forever, daemon=True)
            gt.start()
            try:
                owner_hdr = {"X-Owner-Token": srv.owner_token}

                # Owner creates a private unauthorized archive record
                private_rec = srv.store.create(
                    "机主私密虚构档案",
                    "这段机主私密正文绝不能通过导入冲突被任何 Agent 探测。",
                    ["虚构", "私密"],
                    provenance={
                        "source_name": "虚构云端会话导出",
                        "source_type": "chat",
                        "source_channel": "私密频道",
                        "source_conversation_ref": "conv-secret-01",
                        "external_id": "ext-secret-77",
                    },
                    continuity={"thread_key": "secret-thread", "sequence_no": 7},
                )
                private_id = private_rec["id"]

                # Create two separate agents with import permission (NO grants on private_rec)
                agent_local = srv.store.create_agent("本地导入助手甲", trust_zone="local_stdio")
                srv.store.set_import_permission(agent_local["id"], True)
                agent_cloud = srv.store.create_agent("云端导入助手乙", trust_zone="cloud_remote")
                srv.store.set_import_permission(agent_cloud["id"], True)
                srv.store.update_agent_policy(agent_cloud["id"], allow_remote_import=True)

                probe_same_ext_same_body = {
                    "title": "机主私密虚构档案",
                    "body": "这段机主私密正文绝不能通过导入冲突被任何 Agent 探测。",
                    "tags": ["虚构", "私密"],
                    "provenance": {
                        "source_name": "虚构云端会话导出",
                        "source_type": "chat",
                        "source_channel": "私密频道",
                        "source_conversation_ref": "conv-secret-01",
                        "external_id": "ext-secret-77",
                    },
                    "continuity": {"thread_key": "secret-thread", "sequence_no": 7},
                }
                probe_same_ext_diff_body = dict(probe_same_ext_same_body, body="探测猜测正文版本B。")
                probe_same_seq = {
                    "title": "探测同序号",
                    "body": "探测猜测序号7。",
                    "provenance": {
                        "source_name": "虚构云端会话导出",
                        "source_type": "chat",
                        "source_channel": "私密频道",
                        "source_conversation_ref": "conv-secret-01",
                        "external_id": "ext-probe-88",
                    },
                    "continuity": {"thread_key": "secret-thread", "sequence_no": 7},
                }

                # 1) Local REST /v1/memory/import: exact duplicate, content conflict, and sequence conflict
                #    ALL return identical 200 {"imported": 1} (zero existence/content oracle!)
                for idx, rec_obj in enumerate((probe_same_ext_same_body, probe_same_ext_diff_body, probe_same_seq), 1):
                    code, body = _http_json(
                        srv.server_port,
                        "POST",
                        "/v1/memory/import",
                        {
                            "filename": f"probe_{idx}.json",
                            "mode": "records",
                            "data_b64": _records_b64([rec_obj]),
                        },
                        headers={"Authorization": f"Bearer {agent_local['token']}"},
                    )
                    self.assertEqual(code, 200)
                    self.assertEqual(body, {"imported": 1})
                    serialized = json.dumps(body, ensure_ascii=False)
                    self.assertNotIn(private_id, serialized)
                    self.assertNotIn("conflict", serialized.lower())
                    self.assertNotIn("duplicate", serialized.lower())

                # 2) Local MCP /mcp tools/call memory_import against unauthorized owner record -> identical success
                c_mcp, m_body = _http_json(
                    srv.server_port,
                    "POST",
                    "/mcp",
                    {
                        "jsonrpc": "2.0",
                        "id": 10,
                        "method": "tools/call",
                        "params": {
                            "name": "memory_import",
                            "arguments": {
                                "filename": "mcp_probe.json",
                                "mode": "records",
                                "data_b64": _records_b64([probe_same_ext_diff_body]),
                            },
                        },
                    },
                    headers={"Authorization": f"Bearer {agent_local['token']}"},
                )
                self.assertEqual(c_mcp, 200)
                self.assertFalse(m_body.get("result", {}).get("isError", False))
                m_text = json.dumps(m_body, ensure_ascii=False)
                self.assertNotIn(private_id, m_text)
                self.assertNotIn("conflict", m_text.lower())

                # 3) Cloud Gateway REST /v1/memory/import & /mcp memory_import -> identical zero-oracle success
                #    (also tests cross-Agent collision against Agent A's unapproved pending imports!)
                c_gw, gw_body = _http_json(
                    gw.server_port,
                    "POST",
                    "/v1/memory/import",
                    {
                        "filename": "gw_probe.json",
                        "mode": "records",
                        "data_b64": _records_b64([probe_same_ext_diff_body]),
                    },
                    headers={"Authorization": f"Bearer {agent_cloud['token']}"},
                )
                self.assertEqual(c_gw, 200)
                self.assertEqual(gw_body, {"imported": 1})
                self.assertNotIn(private_id, json.dumps(gw_body))

                c_gw_mcp, gw_mcp_body = _http_json(
                    gw.server_port,
                    "POST",
                    "/mcp",
                    {
                        "jsonrpc": "2.0",
                        "id": 11,
                        "method": "tools/call",
                        "params": {
                            "name": "memory_import",
                            "arguments": {
                                "filename": "gw_mcp_probe.json",
                                "mode": "records",
                                "data_b64": _records_b64([probe_same_seq]),
                            },
                        },
                    },
                    headers={"Authorization": f"Bearer {agent_cloud['token']}"},
                )
                self.assertEqual(c_gw_mcp, 200)
                self.assertFalse(gw_mcp_body.get("result", {}).get("isError", False))
                self.assertNotIn(private_id, json.dumps(gw_mcp_body))

                # 4) Within-batch self-conflict submitted by ONE agent IS rejected with generic 409 (no leaked details)
                self_dup_batch = [
                    {
                        "title": "批内自撞1",
                        "body": "正文A",
                        "provenance": {"source_name": "自撞源", "source_type": "chat", "external_id": "self-1"},
                    },
                    {
                        "title": "批内自撞2",
                        "body": "正文B",
                        "provenance": {"source_name": "自撞源", "source_type": "chat", "external_id": "self-1"},
                    },
                ]
                for target_port, tok in (
                    (srv.server_port, agent_local["token"]),
                    (gw.server_port, agent_cloud["token"]),
                ):
                    c_wb, wb_body = _http_json(
                        target_port,
                        "POST",
                        "/v1/memory/import",
                        {
                            "filename": "self_dup.json",
                            "mode": "records",
                            "data_b64": _records_b64(self_dup_batch),
                        },
                        headers={"Authorization": f"Bearer {tok}"},
                    )
                    self.assertEqual(c_wb, 409)
                    self.assertEqual(wb_body, {"error": "import conflict"})
                    self.assertNotIn("details", wb_body)
                    self.assertNotIn("conflict_type", wb_body)
                    self.assertNotIn("existing_record_id", json.dumps(wb_body))

                # 5) Owner-only /owner/state surfaces source_conflicts + record.import.conflict audits privately
                c_st, state = _http_json(srv.server_port, "GET", "/owner/state", headers=owner_hdr)
                self.assertEqual(c_st, 200)
                self.assertTrue(state["source_conflicts"])
                ext_conflict = next(
                    (c for c in state["source_conflicts"] if c.get("external_id") == "ext-secret-77"),
                    None,
                )
                self.assertIsNotNone(ext_conflict)
                self.assertEqual(ext_conflict["existing_record_id"], private_id)
                self.assertEqual(ext_conflict["kind"], "conflict_external_id")
                self.assertGreaterEqual(len(ext_conflict["pending_record_ids"]), 4)

                audit_actions = [(ev["action"], ev["outcome"]) for ev in state["audit"]]
                self.assertIn(("record.import.conflict", "duplicate_external_id"), audit_actions)
                self.assertIn(("record.import.conflict", "conflict_external_id"), audit_actions)
                self.assertIn(("record.import.conflict", "conflict_thread_sequence"), audit_actions)
                self.assertIn(("agent.import", "within_batch_conflict"), audit_actions)

                # Neither agent can read the owner record or any pending imported record
                self.assertEqual(srv.store.search(agent_local["token"], "机主私密"), [])
                self.assertEqual(srv.store.search(agent_cloud["token"], "机主私密"), [])

                # 6) Owner /owner/import STILL receives full 409 details with existing_record_id
                c_own, own_err = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/import",
                    {
                        "filename": "owner_dup.json",
                        "mode": "records",
                        "data_b64": _records_b64([probe_same_ext_diff_body]),
                    },
                    headers=owner_hdr,
                )
                self.assertEqual(c_own, 409)
                self.assertEqual(own_err["conflict_type"], "conflict_external_id")
                self.assertEqual(own_err["details"]["existing_record_id"], private_id)
            finally:
                gw.shutdown()
                gt.join(timeout=2)
                gw.server_close()
                srv.shutdown()
                thread.join(timeout=2)
                srv.server_close()

    def test_missing_conversation_ref_or_channel_remains_independent_source(self):
        with tempfile.TemporaryDirectory(prefix="rl018-source-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv = server_mod.MemoryHTTPServer(db_path, 0)
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                owner_hdr = {"X-Owner-Token": srv.owner_token}

                # Record 1: has source_channel + source_conversation_ref
                srv.store.create(
                    "有会话引用段1",
                    "带有 conv-alpha 的片段。",
                    ["虚构"],
                    provenance={
                        "source_name": "虚构整理源",
                        "source_type": "chat",
                        "source_channel": "星港频道",
                        "source_conversation_ref": "conv-alpha",
                        "external_id": "m-1",
                    },
                    continuity={"thread_key": "shared-partial-ref", "sequence_no": 1},
                )
                # Record 2: SAME source_name/type/channel, MISSING source_conversation_ref -> independent source!
                srv.store.create(
                    "缺会话引用段1",
                    "缺少 source_conversation_ref 的独立片段。",
                    ["虚构"],
                    provenance={
                        "source_name": "虚构整理源",
                        "source_type": "chat",
                        "source_channel": "星港频道",
                        "external_id": "m-1",
                    },
                    continuity={"thread_key": "shared-partial-ref", "sequence_no": 1},
                )
                # Record 3: SAME source_name/type, MISSING both channel and conversation_ref -> third independent source!
                srv.store.create(
                    "缺渠道与会话段1",
                    "同时缺少渠道与会话引用的独立片段。",
                    ["虚构"],
                    provenance={
                        "source_name": "虚构整理源",
                        "source_type": "chat",
                        "external_id": "m-1",
                    },
                    continuity={"thread_key": "shared-partial-ref", "sequence_no": 1},
                )

                # Unfiltered /owner/thread MUST treat all three as independent sources (no wildcard merge!)
                c_all, body_all = _http_json(
                    srv.server_port,
                    "GET",
                    "/owner/thread?thread_key=shared-partial-ref",
                    headers=owner_hdr,
                )
                self.assertEqual(c_all, 200)
                self.assertTrue(body_all["cross_source_conflict"])
                self.assertTrue(body_all["source_filter_required"])
                self.assertEqual(body_all["records"], [])
                self.assertEqual(len(body_all["sources"]), 3)

                # Filtering with empty source_conversation_ref="" selects ONLY Record 2
                q2 = urlencode(
                    {
                        "thread_key": "shared-partial-ref",
                        "source_name": "虚构整理源",
                        "source_type": "chat",
                        "source_channel": "星港频道",
                        "source_conversation_ref": "",
                    }
                )
                c_2, body_2 = _http_json(srv.server_port, "GET", f"/owner/thread?{q2}", headers=owner_hdr)
                self.assertEqual(c_2, 200)
                self.assertFalse(body_2["cross_source_conflict"])
                self.assertEqual([r["title"] for r in body_2["records"]], ["缺会话引用段1"])
                self.assertIsNone(body_2["active_source"]["source_conversation_ref"])
                self.assertEqual(body_2["active_source"]["source_channel"], "星港频道")

                # Filtering with empty channel & empty conversation_ref selects ONLY Record 3
                q3 = urlencode(
                    {
                        "thread_key": "shared-partial-ref",
                        "source_name": "虚构整理源",
                        "source_type": "chat",
                        "source_channel": "",
                        "source_conversation_ref": "",
                    }
                )
                c_3, body_3 = _http_json(srv.server_port, "GET", f"/owner/thread?{q3}", headers=owner_hdr)
                self.assertEqual(c_3, 200)
                self.assertFalse(body_3["cross_source_conflict"])
                self.assertEqual([r["title"] for r in body_3["records"]], ["缺渠道与会话段1"])
                self.assertIsNone(body_3["active_source"]["source_channel"])
                self.assertIsNone(body_3["active_source"]["source_conversation_ref"])

                # Filtering with conv-alpha selects ONLY Record 1
                q1 = urlencode(
                    {
                        "thread_key": "shared-partial-ref",
                        "source_name": "虚构整理源",
                        "source_type": "chat",
                        "source_channel": "星港频道",
                        "source_conversation_ref": "conv-alpha",
                    }
                )
                c_1, body_1 = _http_json(srv.server_port, "GET", f"/owner/thread?{q1}", headers=owner_hdr)
                self.assertEqual(c_1, 200)
                self.assertFalse(body_1["cross_source_conflict"])
                self.assertEqual([r["title"] for r in body_1["records"]], ["有会话引用段1"])
            finally:
                srv.shutdown()
                thread.join(timeout=2)
                srv.server_close()

    def test_batch_confirmation_only_touches_confirmed_records_never_new_arrivals(self):
        with tempfile.TemporaryDirectory(prefix="rl018-batch-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv = server_mod.MemoryHTTPServer(db_path, 0)
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                owner_hdr = {"X-Owner-Token": srv.owner_token}
                agent = srv.store.create_agent("并发导入助手", trust_zone="local_stdio")
                srv.store.set_import_permission(agent["id"], True)

                # Initial pending records seen by owner
                srv.store.agent_import_records(
                    agent["token"],
                    [
                        {"title": "已审阅待确认A", "body": "内容A"},
                        {"title": "已审阅待确认B", "body": "内容B"},
                    ],
                )
                initial_pending = [r for r in srv.store.list_records() if r["review_status"] == "pending_review"]
                self.assertEqual(len(initial_pending), 2)
                seen_ids = [r["id"] for r in initial_pending]
                seen_versions = {r["id"]: r["version"] for r in initial_pending}

                # New pending records arrive BEFORE owner submits confirmation!
                srv.store.agent_import_records(
                    agent["token"],
                    [
                        {"title": "并发新到待审C", "body": "尚未经机主查看C"},
                        {"title": "并发新到待审D", "body": "尚未经机主查看D"},
                    ],
                )
                all_now = srv.store.list_records()
                new_rows = [r for r in all_now if r["id"] not in seen_versions]
                self.assertEqual(len(new_rows), 2)
                new_ids = {r["id"] for r in new_rows}

                # 1) Blind all_pending=True WITHOUT expected_versions MUST be rejected (400)
                c_blind, _ = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/records/review-batch",
                    {"all_pending": True, "status": "confirmed"},
                    headers=owner_hdr,
                )
                self.assertEqual(c_blind, 400)
                self.assertEqual(
                    len([r for r in srv.store.list_records() if r["review_status"] == "pending_review"]),
                    4,
                )

                # 2) all_pending=True WITH explicit expected_versions only confirms seen records,
                #    leaving newly arrived C & D untouched and reported in unreviewed_ids!
                c_ok, res = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/records/review-batch",
                    {
                        "all_pending": True,
                        "status": "confirmed",
                        "expected_versions": seen_versions,
                    },
                    headers=owner_hdr,
                )
                self.assertEqual(c_ok, 200)
                self.assertEqual(res["updated"], 2)
                self.assertEqual(set(res["record_ids"]), set(seen_ids))
                self.assertEqual(set(res["unreviewed_ids"]), new_ids)
                self.assertTrue(res["partial"])

                after = {r["id"]: r["review_status"] for r in srv.store.list_records()}
                for sid in seen_ids:
                    self.assertEqual(after[sid], "confirmed")
                for nid in new_ids:
                    self.assertEqual(after[nid], "pending_review")

                # 3) Explicit record_ids + expected_versions on a subset confirms ONLY that single record
                batch2_id = new_rows[0]["import_batch_id"]
                one_new = new_rows[0]
                other_new = new_rows[1]
                c_sub, res_sub = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/records/review-batch",
                    {
                        "import_batch_id": batch2_id,
                        "status": "confirmed",
                        "expected_versions": {one_new["id"]: one_new["version"]},
                    },
                    headers=owner_hdr,
                )
                self.assertEqual(c_sub, 200)
                self.assertEqual(res_sub["updated"], 1)
                self.assertEqual(res_sub["record_ids"], [one_new["id"]])
                self.assertEqual(res_sub["unreviewed_ids"], [other_new["id"]])
                self.assertTrue(res_sub["partial"])

                final_status = {r["id"]: r["review_status"] for r in srv.store.list_records()}
                self.assertEqual(final_status[one_new["id"]], "confirmed")
                self.assertEqual(final_status[other_new["id"]], "pending_review")
                self.assertEqual(srv.store.list_grants(), [])
            finally:
                srv.shutdown()
                thread.join(timeout=2)
                srv.server_close()

    def test_windows_cli_quoting_and_parsing_roundtrip_and_ui_invariants(self):
        # Round-trip Windows list2cmdline + _split_cli_command across tricky spaces, quotes, trailing backslashes
        samples = [
            [
                r"C:\Program Files\Python312\python.exe",
                "-m",
                "recallleaf.snapshot",
                "restore",
                "snap-20261230-001",
                "--data",
                r"D:\RecallLeaf Data\Archive Folder\memory.sqlite3",
                "--archive-id",
                "rl_arch_synthetic_018",
                "--yes",
            ],
            [
                r"C:\Tools\Dir With Space\python.exe",
                r"D:\Trailing Backslash\\",
                'arg "with" quotes',
                "",
                "plain",
            ],
        ]
        for argv in samples:
            cmd = " ".join(subprocess.list2cmdline([part]) for part in argv)
            parsed = _split_cli_command(cmd, windows=True)
            self.assertEqual(parsed, argv)
            # No literal surrounding quotes leaked into executable or path tokens
            self.assertFalse(parsed[0].startswith('"'))
            self.assertFalse(parsed[0].endswith('"'))

        # Verify server.py uses subprocess.list2cmdline on Windows
        server_src = (REPO_ROOT / "public_memory" / "server.py").read_text("utf-8")
        self.assertIn("subprocess.list2cmdline([value])", server_src)

        # Verify UI never sends all_pending:true and always sends all 4 thread source filter keys
        js = (REPO_ROOT / "public_memory" / "ui" / "app.js").read_text("utf-8")
        self.assertNotIn("all_pending:true", js)
        self.assertIn("params.push('source_conversation_ref='+encodeURIComponent(sourceFilter.source_conversation_ref||''))", js)
        self.assertIn("params.push('source_channel='+encodeURIComponent(sourceFilter.source_channel||''))", js)
        self.assertIn("unreviewed_ids", js)
        self.assertIn("source_conflicts", js)

        # Verify version 0.3.0 alignment
        self.assertEqual(public_memory.__version__, "0.3.0")
        self.assertEqual(recallleaf.__version__, "0.3.0")
        pyproject_txt = (REPO_ROOT / "pyproject.toml").read_text("utf-8")
        self.assertIn('version = "0.3.0"', pyproject_txt)


if __name__ == "__main__":
    unittest.main()
