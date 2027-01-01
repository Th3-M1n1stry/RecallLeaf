"""RecallLeaf 0.1.6 synthetic regression suite.

Covers:
1. P2 fix: audit events written on error paths (`startup_brief` and all other
   transaction-scoped audit-then-raise sites) persist reliably instead of
   rolling back with the raised exception, plus an AST guard over `store.py`.
2. Batch review (`pending_review`) via store and `/owner/records/review-batch`
   while preserving default-deny sharing.
3. Optional conversation continuity (`thread_key`, `sequence_no`,
   `continuity_state`, `gap_note`) & extended neutral provenance round-trip
   and `/owner/thread` gap diagnostics (zero platform-specific parsers).
4. Live verifiable original evidence (`POST /owner/evidence/verify`: verified,
   quote_mismatch, hash_mismatch, original_missing, no_evidence) while keeping
   raw original attachments 100% invisible to Agents.
5. Local SQLite pre-upgrade snapshots, integrity verification, tamper detection,
   and safe offline rollback + CLI (`public_memory.snapshot` / `recallleaf.snapshot`)
   with zero private absolute paths in manifests or `/owner/state`.
6. UI hook preservation (`browser-check.cjs` invariants, `#excerpt` isolation
   from quick grant presets, zero browser storage APIs).

All fixtures are 100% fictional.
"""
from __future__ import annotations

import ast
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

import public_memory
import recallleaf
from public_memory import importer, server, snapshot, store as store_mod


REPO_ROOT = Path(__file__).resolve().parent.parent


def _http_json(port: int, method: str, path: str, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = dict(headers or {})
    raw = None
    if body is not None:
        raw = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json; charset=utf-8"
    try:
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        parsed = json.loads(data.decode("utf-8")) if data else None
        return resp.status, parsed
    finally:
        conn.close()


class TestRecallLeaf016AuditPersistence(unittest.TestCase):
    """P2: Denied / error-path audit entries must commit before raising."""

    def test_startup_brief_denied_events_persist_store_and_http(self):
        with tempfile.TemporaryDirectory(prefix="rl016-audit-") as tmp:
            db_path = Path(tmp) / "audit.sqlite3"
            srv = server.MemoryHTTPServer(db_path, 0)
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            try:
                port = srv.server_port
                owner_hdr = {"X-Owner-Token": srv.owner_token}

                agent = srv.store.create_agent("雾港书斋虚构助手", trust_zone="local_stdio")
                rec = srv.store.create("虚构偏好", "习惯晨起泡一壶桂花乌龙", ["虚构"])
                srv.store.grant(
                    agent["id"],
                    rec["id"],
                    "晨起偏爱桂花乌龙（虚构摘要）",
                    brief_slot="preferences",
                )

                # 1) Invalid token via HTTP /v1/memory/brief -> 403 + persisted denied audit
                code, _ = _http_json(
                    port,
                    "GET",
                    "/v1/memory/brief",
                    headers={"Authorization": "Bearer invalid-synthetic-token-016"},
                )
                self.assertEqual(code, 403)

                # 2) Kill Switch active via store.startup_brief -> PermissionError + persisted paused audit
                srv.store.set_kill_switch(True)
                with self.assertRaises(PermissionError):
                    srv.store.startup_brief(agent["token"])
                srv.store.set_kill_switch(False)

                # 3) Revoked token via HTTP /v1/memory/brief -> 403 + persisted denied audit
                srv.store.revoke_agent(agent["id"])
                code2, _ = _http_json(
                    port,
                    "GET",
                    "/v1/memory/brief",
                    headers={"Authorization": f"Bearer {agent['token']}"},
                )
                self.assertEqual(code2, 403)

                # 4) Verify brief denied & paused events persisted and are visible in /owner/state
                code_state, state = _http_json(port, "GET", "/owner/state", headers=owner_hdr)
                self.assertEqual(code_state, 200)
                brief_denials = [
                    ev
                    for ev in state["audit"]
                    if ev["action"] == "agent.brief" and ev["outcome"] == "denied"
                ]
                brief_paused = [
                    ev
                    for ev in state["audit"]
                    if ev["action"] == "agent.brief" and ev["outcome"] == "paused"
                ]
                self.assertEqual(len(brief_denials), 2)
                self.assertEqual(len(brief_paused), 1)
            finally:
                srv.shutdown()
                thread.join(timeout=2)
                srv.server_close()

    def test_other_transaction_error_paths_persist_audit(self):
        with tempfile.TemporaryDirectory(prefix="rl016-audit-all-") as tmp:
            st = store_mod.MemoryStore(Path(tmp) / "audit_all.sqlite3")
            agent_no_priv = st.create_agent("只读虚构助手", trust_zone="local_stdio")
            agent_notes = st.create_agent("手记虚构助手", trust_zone="local_stdio")
            st.set_notes_permission(agent_notes["id"], True)

            # check_import_permission denied
            with self.assertRaises(PermissionError):
                st.check_import_permission(agent_no_priv["token"])

            # agent_list_notes denied (invalid token)
            with self.assertRaises(PermissionError):
                st.agent_list_notes("invalid-note-token-016")

            # agent_read_note not_found (returns None) & denied (invalid token raises PermissionError)
            self.assertIsNone(st.agent_read_note(agent_notes["token"], "missing-note-id-016"))
            with self.assertRaises(PermissionError):
                st.agent_read_note("invalid-read-token-016", "missing-note-id-016")

            # agent_edit_note denied (no notes permission) & version conflict
            created = st.agent_write_note(
                agent_notes["token"],
                "reflection",
                "虚构手记甲",
                "第一版内容：整理虚构茶室清单",
            )
            with self.assertRaises(PermissionError):
                st.agent_edit_note(
                    agent_no_priv["token"],
                    created["id"],
                    expected_version=1,
                    body="未授权修改",
                )
            with self.assertRaises(ValueError):
                st.agent_edit_note(
                    agent_notes["token"],
                    created["id"],
                    expected_version=99,
                    body="冲突修改",
                )

            # set_note_status not_found
            with self.assertRaises(KeyError):
                st.set_note_status("missing-note-id-016", "archived")

            audit_pairs = {(ev["action"], ev["outcome"]) for ev in st.audit_log(limit=200)}
            self.assertIn(("agent.import", "denied"), audit_pairs)
            self.assertIn(("agent.note.list", "denied"), audit_pairs)
            self.assertIn(("agent.note.read", "not_found"), audit_pairs)
            self.assertIn(("agent.note.read", "denied"), audit_pairs)
            self.assertIn(("agent.note.edit", "denied"), audit_pairs)
            self.assertIn(("agent.note.edit", "conflict"), audit_pairs)
            self.assertIn(("note.status", "not_found"), audit_pairs)

    def test_ast_guard_no_raise_inside_transaction_after_audit(self):
        """Static guard: no `with self._transaction()` block in store.py calls `_audit` then raises."""
        src = (REPO_ROOT / "public_memory" / "store.py").read_text("utf-8")
        tree = ast.parse(src)

        def _is_tx_with(node: ast.With) -> bool:
            for item in node.items:
                call = item.context_expr
                if (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "_transaction"
                ):
                    return True
            return False

        def _contains_audit(stmts) -> bool:
            for st in stmts:
                for sub in ast.walk(st):
                    if (
                        isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Attribute)
                        and sub.func.attr == "_audit"
                    ):
                        return True
            return False

        def _has_direct_raise_after_audit(stmts) -> list[int]:
            hits = []
            seen_audit = False
            for st in stmts:
                if isinstance(st, ast.Raise) and seen_audit:
                    hits.append(st.lineno)
                if _contains_audit([st]):
                    seen_audit = True
                for child_list_name in ("body", "orelse", "finalbody"):
                    child_list = getattr(st, child_list_name, None)
                    if isinstance(child_list, list):
                        if seen_audit:
                            for sub in child_list:
                                if isinstance(sub, ast.Raise):
                                    hits.append(sub.lineno)
                        hits.extend(_has_direct_raise_after_audit(child_list))
                if isinstance(st, ast.Try):
                    for h in st.handlers:
                        hits.extend(_has_direct_raise_after_audit(h.body))
            return hits

        offenders = []
        for node in ast.walk(tree):
            if isinstance(node, ast.With) and _is_tx_with(node):
                offenders.extend(_has_direct_raise_after_audit(node.body))
        self.assertEqual(offenders, [], f"Found raise-after-_audit inside _transaction at lines: {offenders}")


class TestRecallLeaf016BatchContinuityEvidence(unittest.TestCase):
    """Batch review, conversation continuity + gap diagnostics, and live original evidence verification."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rl016-http-")
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "archive.sqlite3"
        self.srv = server.MemoryHTTPServer(self.db_path, 0)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

        def _stop():
            self.srv.shutdown()
            self.thread.join(timeout=2)
            self.srv.server_close()

        self.addCleanup(_stop)
        self.port = self.srv.server_port
        self.owner_hdr = {"X-Owner-Token": self.srv.owner_token}

    def test_batch_review_by_batch_ids_and_all_pending_preserves_default_deny(self):
        agent = self.srv.store.create_agent("青檐书馆虚构助手", trust_zone="local_stdio")
        self.srv.store.set_import_permission(agent["id"], True)

        # Agent submits 2 pending records in batch A and 2 pending records in batch B
        count_a = self.srv.store.agent_import_records(
            agent["token"],
            [
                {
                    "title": "虚构待审甲",
                    "body": "批甲第一条",
                    "tags": ["虚构"],
                    "provenance": {"source_name": "虚构批甲", "source_type": "export", "external_id": "ba-1"},
                },
                {
                    "title": "虚构待审乙",
                    "body": "批甲第二条",
                    "tags": ["虚构"],
                    "provenance": {"source_name": "虚构批甲", "source_type": "export", "external_id": "ba-2"},
                },
            ],
        )
        self.assertEqual(count_a, 2)
        count_b = self.srv.store.agent_import_records(
            agent["token"],
            [
                {
                    "title": "虚构待审丙",
                    "body": "批乙第一条",
                    "tags": ["虚构"],
                    "provenance": {"source_name": "虚构批乙", "source_type": "export", "external_id": "bb-1"},
                },
                {
                    "title": "虚构待审丁",
                    "body": "批乙第二条",
                    "tags": ["虚构"],
                    "provenance": {"source_name": "虚构批乙", "source_type": "export", "external_id": "bb-2"},
                },
            ],
        )
        self.assertEqual(count_b, 2)

        all_recs = self.srv.store.list_records()
        batch_a_recs = [r for r in all_recs if r["title"] in ("虚构待审甲", "虚构待审乙")]
        batch_b_recs = [r for r in all_recs if r["title"] in ("虚构待审丙", "虚构待审丁")]
        batch_a_id = batch_a_recs[0]["import_batch_id"]
        self.assertTrue(batch_a_id)
        self.assertTrue(all(r["review_status"] == "pending_review" for r in all_recs))

        # 1) Confirm batch A by import_batch_id
        code, res = _http_json(
            self.port,
            "POST",
            "/owner/records/review-batch",
            {"import_batch_id": batch_a_id, "status": "confirmed"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(res["updated"], 2)
        self.assertEqual(res["status"], "confirmed")

        # 2) Confirm 1 record from batch B by explicit record_ids
        rid_b1 = batch_b_recs[0]["id"]
        rid_b2 = batch_b_recs[1]["id"]
        code2, res2 = _http_json(
            self.port,
            "POST",
            "/owner/records/review-batch",
            {"record_ids": [rid_b1], "status": "confirmed"},
            headers=self.owner_hdr,
        )
        self.assertEqual(code2, 200)
        self.assertEqual(res2["updated"], 1)
        self.assertEqual(res2["record_ids"], [rid_b1])

        # 3) Confirm remaining pending records with all_pending=True + explicit expected_versions
        code3, res3 = _http_json(
            self.port,
            "POST",
            "/owner/records/review-batch",
            {
                "all_pending": True,
                "status": "confirmed",
                "expected_versions": {rid_b2: batch_b_recs[1]["version"]},
            },
            headers=self.owner_hdr,
        )
        self.assertEqual(code3, 200)
        self.assertEqual(res3["updated"], 1)
        self.assertEqual(res3["record_ids"], [rid_b2])

        # 4) Reject ambiguous selector combination
        code_bad, _ = _http_json(
            self.port,
            "POST",
            "/owner/records/review-batch",
            {"all_pending": True, "import_batch_id": batch_a_id},
            headers=self.owner_hdr,
        )
        self.assertEqual(code_bad, 400)

        # 5) Default-deny invariant: batch confirming NEVER creates grants for any agent
        _, state = _http_json(self.port, "GET", "/owner/state", headers=self.owner_hdr)
        self.assertEqual(state["grants"], [])
        self.assertTrue(all(r["review_status"] == "confirmed" for r in state["records"]))
        brief = self.srv.store.startup_brief(agent["token"])
        self.assertEqual(brief["sections"]["preferences"], [])
        self.assertEqual(brief["sections"]["recent"], [])
        self.assertEqual(brief["sections"]["active"], [])
        self.assertEqual(self.srv.store.search(agent["token"], "虚构待审"), [])

    def test_continuity_and_extended_provenance_roundtrip_and_thread_gaps(self):
        # 1) Minimal provenance stays backward compatible (no extra keys added)
        minimal = self.srv.store.create(
            "基线兼容记录",
            "用于确认旧格式 provenance 不多出字段",
            ["虚构"],
            provenance={"source_name": "虚构任务", "source_type": "export", "external_id": "test-1"},
        )
        self.assertEqual(
            minimal["provenance"],
            {"source_name": "虚构任务", "source_type": "export", "external_id": "test-1"},
        )
        self.assertIsNone(minimal["continuity"])
        self.assertIsNone(minimal["evidence"])

        # 2) Import V1 JSON with extended neutral provenance + continuity + gap markers
        payload = {
            "schema_version": 1,
            "records": [
                {
                    "title": "星港夜谈·第1段",
                    "body": "决定把虚构手账迁到本地开放格式。",
                    "tags": ["虚构", "连续对话"],
                    "occurred_at": "2026-08-01",
                    "provenance": {
                        "source_name": "虚构对话整理",
                        "source_type": "chat",
                        "external_id": "turn-001",
                        "source_channel": "虚构双人频道",
                        "source_actor_alias": "青禾（虚构）",
                        "source_conversation_ref": "conv-starport-01",
                    },
                    "continuity": {
                        "thread_key": "thread-starport-01",
                        "sequence_no": 1,
                        "continuity_state": "complete",
                    },
                },
                {
                    "title": "星港夜谈·第3段",
                    "body": "跳过第2段后继续讨论时间线导出格式。",
                    "tags": ["虚构", "连续对话"],
                    "occurred_at": "2026-08-02",
                    "provenance": {
                        "source_name": "虚构对话整理",
                        "source_type": "chat",
                        "external_id": "turn-003",
                        "source_channel": "虚构双人频道",
                        "source_actor_alias": "墨岚（虚构）",
                        "source_conversation_ref": "conv-starport-01",
                    },
                    "continuity": {
                        "thread_key": "thread-starport-01",
                        "sequence_no": 3,
                        "continuity_state": "gap_before",
                        "gap_note": "第2段尚未从原件整理导入",
                    },
                },
                {
                    "title": "星港夜谈·第4段（缺图）",
                    "body": "原件中此处附有一张虚构草图未同步。",
                    "tags": ["虚构", "连续对话"],
                    "occurred_at": "2026-08-03",
                    "provenance": {
                        "source_name": "虚构对话整理",
                        "source_type": "chat",
                        "external_id": "turn-004",
                        "source_channel": "虚构双人频道",
                        "source_conversation_ref": "conv-starport-01",
                    },
                    "continuity": {
                        "thread_key": "thread-starport-01",
                        "sequence_no": 4,
                        "continuity_state": "missing_media",
                        "gap_note": "缺少一张虚构手绘草图",
                    },
                },
            ],
        }
        parsed = importer.prepare_import(
            "fictional_thread.json",
            json.dumps(payload).encode("utf-8"),
            mode="records",
        )
        self.assertEqual(len(parsed), 3)
        self.srv.store.import_records(parsed)

        # 3) Query /owner/thread -> ordered by sequence_no + gap diagnostics
        code, th = _http_json(
            self.port,
            "GET",
            "/owner/thread?thread_key=thread-starport-01",
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(th["count"], 3)
        self.assertEqual([r["continuity"]["sequence_no"] for r in th["records"]], [1, 3, 4])
        self.assertEqual(th["records"][0]["provenance"]["source_channel"], "虚构双人频道")
        self.assertEqual(th["records"][0]["provenance"]["source_actor_alias"], "青禾（虚构）")
        self.assertEqual(th["records"][0]["provenance"]["source_conversation_ref"], "conv-starport-01")
        gap_kinds = [g["kind"] for g in th["gaps"]]
        self.assertIn("sequence_gap", gap_kinds)
        self.assertIn("missing_media", gap_kinds)
        seq_gap = next(g for g in th["gaps"] if g["kind"] == "sequence_gap")
        self.assertEqual((seq_gap["expected_from"], seq_gap["expected_to"]), (2, 2))

        # 4) Export round-trip preserves continuity & extended provenance
        exported = self.srv.store.export_records()
        exported_r1 = next(
            r for r in exported["records"] if (r.get("provenance") or {}).get("external_id") == "turn-001"
        )
        self.assertEqual(exported_r1["continuity"]["thread_key"], "thread-starport-01")
        self.assertEqual(exported_r1["provenance"]["source_channel"], "虚构双人频道")

        # 5) Strict allowlist & absolute-path rejection
        bad_path = "/".join(["", "synthetic", "private", "dir"])
        bad_prepared = importer.prepare_import(
            "bad_cont.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "records": [
                        {
                            "title": "非法连续性",
                            "body": "测试",
                            "continuity": {"thread_key": bad_path},
                        }
                    ],
                }
            ).encode("utf-8"),
            mode="records",
        )
        with self.assertRaises(ValueError):
            self.srv.store.import_records(bad_prepared)
        with self.assertRaises(ValueError):
            importer.prepare_import(
                "bad_key.json",
                json.dumps(
                    {
                        "schema_version": 1,
                        "records": [
                            {
                                "title": "未知字段",
                                "body": "测试",
                                "continuity": {"thread_key": "ok", "unknown_field": 1},
                            }
                        ],
                    }
                ).encode("utf-8"),
                mode="records",
            )

    def test_verifiable_original_evidence_and_agent_isolation(self):
        raw_text = (
            "2026-08-10 虚构星港日志原件\n"
            "青禾：我们约定把每季虚构书单整理进续页档案。\n"
            "墨岚：好，只保留核心摘要，原件仅供机主核验。\n"
        )
        raw_bytes = raw_text.encode("utf-8")
        raw_sha = hashlib.sha256(raw_bytes).hexdigest()

        orig_parsed = importer.prepare_import("starport_log_20260810.txt", raw_bytes, mode="original")
        orig_rec = self.srv.store.import_records(orig_parsed)[0]
        orig_id = orig_rec["id"]

        # 1) Verified record (hash + verbatim quote match)
        rec_ok = self.srv.store.create(
            "虚构季度书单约定",
            "两位虚构角色约定每季将书单整理进续页。",
            ["虚构", "证据"],
            evidence={
                "original_record_id": orig_id,
                "original_sha256": raw_sha,
                "locator": "line:2",
                "source_quote": "我们约定把每季虚构书单整理进续页档案。",
            },
        )
        code, ver_ok = _http_json(
            self.port,
            "POST",
            "/owner/evidence/verify",
            {"record_id": rec_ok["id"]},
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(ver_ok["status"], "verified")
        self.assertTrue(ver_ok["sha256_match"])
        self.assertTrue(ver_ok["quote_checked"])
        self.assertTrue(ver_ok["quote_found"])
        self.assertEqual(ver_ok["original_record_id"], orig_id)

        # 2) Quote mismatch
        rec_qbad = self.srv.store.create(
            "引文偏差记录",
            "测试不存在于原件的引文",
            ["虚构"],
            evidence={
                "original_record_id": orig_id,
                "original_sha256": raw_sha,
                "source_quote": "这句虚构引文并不存在于原件中",
            },
        )
        code, ver_qbad = _http_json(
            self.port,
            "POST",
            "/owner/evidence/verify",
            {"record_id": rec_qbad["id"]},
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(ver_qbad["status"], "quote_mismatch")
        self.assertTrue(ver_qbad["sha256_match"])
        self.assertFalse(ver_qbad["quote_found"])

        # 3) Original missing (valid 32-char hex ID), malformed ID rejected, & no_evidence
        with self.assertRaises(ValueError):
            self.srv.store.create(
                "非法原件ID",
                "格式不合法的原件引用应被拒绝",
                ["虚构"],
                evidence={"original_record_id": "nonexistent-original-id"},
            )
        rec_missing = self.srv.store.create(
            "缺原件记录",
            "指向不存在的原件 ID",
            ["虚构"],
            evidence={"original_record_id": "0" * 32},
        )
        code, ver_miss = _http_json(
            self.port,
            "POST",
            "/owner/evidence/verify",
            {"record_id": rec_missing["id"]},
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(ver_miss["status"], "original_missing")

        rec_plain = self.srv.store.create("无证据记录", "普通手工记录", ["虚构"])
        code, ver_plain = _http_json(
            self.port,
            "POST",
            "/owner/evidence/verify",
            {"record_id": rec_plain["id"]},
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(ver_plain["status"], "no_evidence")

        # 4) Agent isolation: even if rec_ok is granted to an Agent, raw original attachment is NEVER exposed
        agent = self.srv.store.create_agent("核验隔离虚构助手", trust_zone="local_stdio")
        grant_id = self.srv.store.grant(
            agent["id"],
            rec_ok["id"],
            "每季整理虚构书单（仅脱敏摘要）",
            brief_slot="active",
        )
        read_payload = self.srv.store.read(agent["token"], grant_id)
        self.assertNotIn("墨岚：好，只保留核心摘要，原件仅供机主核验。", json.dumps(read_payload, ensure_ascii=False))
        # Agent cannot read original_file record directly or download /owner/attachment
        self.assertIsNone(self.srv.store.read(agent["token"], orig_id))
        code_att, _ = _http_json(
            self.port,
            "GET",
            f"/owner/attachment/{orig_id}",
            headers={"Authorization": f"Bearer {agent['token']}"},
        )
        self.assertEqual(code_att, 403)

        # 5) Tamper detection: corrupt attachment BLOB directly in SQLite -> hash_mismatch
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "UPDATE attachments SET data=? WHERE record_id=?",
                (b"tampered-synthetic-bytes", orig_id),
            )
            conn.commit()
        code, ver_tamper = _http_json(
            self.port,
            "POST",
            "/owner/evidence/verify",
            {"record_id": rec_ok["id"]},
            headers=self.owner_hdr,
        )
        self.assertEqual(code, 200)
        self.assertEqual(ver_tamper["status"], "hash_mismatch")
        self.assertFalse(ver_tamper["sha256_match"])


class TestRecallLeaf016SnapshotsAndRollback(unittest.TestCase):
    """Pre-upgrade snapshots, integrity verification, tamper detection, offline rollback, and CLI."""

    def _create_legacy_v5_db(self, db_path: Path) -> None:
        """Create a minimal valid RecallLeaf v5 DB (before 0.1.6 schema v6 columns)."""
        with closing(sqlite3.connect(db_path)) as conn:
            conn.execute(f"PRAGMA application_id = {store_mod.PUBLIC_DB_ID}")
            conn.execute("PRAGMA user_version = 5")
            conn.executescript(
                """
                CREATE TABLE records (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '[]',
                    source_name TEXT,
                    source_type TEXT,
                    external_id TEXT,
                    imported_by_agent_id TEXT,
                    version INTEGER NOT NULL DEFAULT 1,
                    occurred_at TEXT,
                    record_kind TEXT NOT NULL DEFAULT 'fact',
                    review_status TEXT NOT NULL DEFAULT 'confirmed',
                    import_batch_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE audit (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    agent_id TEXT,
                    record_id TEXT,
                    outcome TEXT NOT NULL DEFAULT 'ok'
                );
                """
            )
            conn.execute(
                "INSERT INTO records(id,title,body,tags,source_name,source_type,version,"
                "record_kind,review_status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "rec-legacy-v5-001",
                    "旧版虚构记忆",
                    "在架构版本 5 写入的虚构测试记录",
                    '["虚构"]',
                    "手工录入",
                    "other",
                    1,
                    "fact",
                    "confirmed",
                    "2026-07-01T00:00:00+00:00",
                    "2026-07-01T00:00:00+00:00",
                ),
            )
            conn.commit()

    def test_pre_upgrade_auto_snapshot_on_v5_and_no_noise_on_fresh_db(self):
        with tempfile.TemporaryDirectory(prefix="rl016-upgrade-") as tmp:
            base = Path(tmp)

            # 1) Fresh DB should NOT create a pre-upgrade snapshot
            fresh_db = base / "fresh.sqlite3"
            store_mod.MemoryStore(fresh_db)
            self.assertEqual(snapshot.list_snapshots(fresh_db), [])

            # 2) Existing v5 DB triggers automatic pre-upgrade snapshot before v6 migration
            v5_db = base / "v5_upgrade.sqlite3"
            self._create_legacy_v5_db(v5_db)
            st = store_mod.MemoryStore(v5_db)
            with closing(sqlite3.connect(v5_db)) as conn:
                user_ver = int(conn.execute("PRAGMA user_version").fetchone()[0])
            self.assertEqual(user_ver, 8)

            snaps = snapshot.list_snapshots(v5_db)
            self.assertEqual(len(snaps), 1)
            self.assertEqual(snaps[0]["reason"], "pre-upgrade")
            self.assertEqual(snaps[0]["schema_version"], 5)
            self.assertEqual(snaps[0]["counts"]["records"], 1)

            # Existing record survived migration intact
            recs = st.list_records()
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0]["title"], "旧版虚构记忆")

            # Audit log recorded snapshot.pre_upgrade
            actions = [ev["action"] for ev in st.audit_log(limit=20)]
            self.assertIn("snapshot.pre_upgrade", actions)

            # Manifest contains zero absolute private paths
            manifest_text = (snapshot.snapshot_dir_for_db(v5_db) / "manifest.json").read_text("utf-8")
            self.assertNotIn(str(base), manifest_text)

    def test_http_snapshot_create_verify_tamper_and_cli_safe_rollback(self):
        with tempfile.TemporaryDirectory(prefix="rl016-snap-cli-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv = server.MemoryHTTPServer(db_path, 0)
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            port = srv.server_port
            owner_hdr = {"X-Owner-Token": srv.owner_token}
            try:
                r1 = srv.store.create("快照前虚构记录", "这份虚构内容应在回退后保留", ["虚构"])
                code, created = _http_json(
                    port,
                    "POST",
                    "/owner/snapshots/create",
                    {"note": "批量整理前手动备份"},
                    headers=owner_hdr,
                )
                self.assertEqual(code, 200)
                snap_id = created["id"]
                self.assertEqual(created["reason"], "manual")
                self.assertEqual(created["counts"]["records"], 1)

                # Verify via HTTP
                code_v, ver = _http_json(
                    port,
                    "POST",
                    "/owner/snapshots/verify",
                    {"id": snap_id},
                    headers=owner_hdr,
                )
                self.assertEqual(code_v, 200)
                self.assertTrue(ver["ok"])
                self.assertTrue(ver["sha256_match"])
                self.assertTrue(ver["integrity_ok"])

                # /owner/state exposes snapshots and schema_version with zero absolute paths
                code_s, state = _http_json(port, "GET", "/owner/state", headers=owner_hdr)
                self.assertEqual(code_s, 200)
                self.assertEqual(state["runtime"]["schema_version"], 8)
                self.assertEqual(len(state["snapshots"]), 1)
                self.assertNotIn(str(Path(tmp)), json.dumps(state))

                # Mutate DB after snapshot
                srv.store.create("误操作新增虚构记录", "回退后此条应消失", ["虚构"])
                self.assertEqual(len(srv.store.list_records()), 2)

                # Create a second snapshot and tamper with it to confirm mismatch detection
                code_t, snap_tamper = _http_json(
                    port,
                    "POST",
                    "/owner/snapshots/create",
                    {"note": "用于校验篡改检测"},
                    headers=owner_hdr,
                )
                self.assertEqual(code_t, 200)
                tamper_file = snapshot.snapshot_dir_for_db(db_path) / f"{snap_tamper['id']}.sqlite3"
                tamper_file.write_bytes(tamper_file.read_bytes()[:-16] + b"0123456789abcdef")
                code_tv, ver_bad = _http_json(
                    port,
                    "POST",
                    "/owner/snapshots/verify",
                    {"id": snap_tamper["id"]},
                    headers=owner_hdr,
                )
                self.assertEqual(code_tv, 200)
                self.assertFalse(ver_bad["ok"])
                self.assertFalse(ver_bad["sha256_match"])
            finally:
                srv.shutdown()
                thread.join(timeout=2)
                srv.server_close()

            # Offline CLI tests (both `public_memory.snapshot` and `recallleaf.snapshot`)
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            proc_list = subprocess.run(
                [sys.executable, "-B", "-m", "recallleaf.snapshot", "list", "--data", str(db_path)],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_list.returncode, 0, proc_list.stderr)
            listed = json.loads(proc_list.stdout)
            self.assertGreaterEqual(len(listed["snapshots"]), 2)

            # Restore without --yes fails safely with exit code 2
            proc_no_yes = subprocess.run(
                [sys.executable, "-B", "-m", "public_memory.snapshot", "restore", snap_id, "--data", str(db_path)],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_no_yes.returncode, 2)

            # Restore tampered snapshot is refused (exit code 1)
            proc_bad_restore = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "public_memory.snapshot",
                    "restore",
                    snap_tamper["id"],
                    "--data",
                    str(db_path),
                    "--yes",
                ],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_bad_restore.returncode, 1)

            # Restore valid snapshot with --yes succeeds, auto-creates pre-rollback safety snapshot, restores DB to 1 record
            proc_restore = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "public_memory.snapshot",
                    "restore",
                    snap_id,
                    "--data",
                    str(db_path),
                    "--yes",
                ],
                cwd=str(REPO_ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc_restore.returncode, 0, proc_restore.stderr)
            res_json = json.loads(proc_restore.stdout)
            self.assertTrue(res_json["ok"])
            self.assertEqual(res_json["restored_id"], snap_id)
            self.assertTrue(res_json["safety_snapshot_id"])

            reopened = store_mod.MemoryStore(db_path)
            after_recs = reopened.list_records()
            self.assertEqual(len(after_recs), 1)
            self.assertEqual(after_recs[0]["id"], r1["id"])
            all_snaps = snapshot.list_snapshots(db_path)
            self.assertTrue(
                any(s["id"] == res_json["safety_snapshot_id"] and s["reason"] == "pre-rollback" for s in all_snaps)
            )


class TestRecallLeaf016UIAndVersionInvariants(unittest.TestCase):
    """Preserve all browser-check.cjs hooks, zero browser storage, and 0.1.6 UI additions."""

    def test_version_alignment_and_ui_hooks(self):
        self.assertEqual(public_memory.__version__, "0.6.1")
        self.assertEqual(recallleaf.__version__, "0.6.1")

        html = (REPO_ROOT / "public_memory" / "ui" / "index.html").read_text("utf-8")
        js = (REPO_ROOT / "public_memory" / "ui" / "app.js").read_text("utf-8")

        # Preserved browser-check.cjs hooks
        for dom_id in (
            "newTitle",
            "newBody",
            "newTags",
            "grantAgent",
            "grantRecord",
            "excerpt",
            "importFile",
            "importMode",
            "oneTimeToken",
            "refresh",
        ):
            self.assertIn(f'id="{dom_id}"', html)

        # Preserved provenance label format when extended fields are absent
        self.assertIn("'来源：'+name+' · '+type+shown+extraStr", js)

        # New 0.1.6 UX elements
        for dom_id in (
            "pendingQueueCard",
            "threadDialog",
            "evidenceDialog",
            "snapshotCard",
            "snapshotNoteInput",
            "createSnapshotBtn",
            "snapshotList",
        ):
            self.assertIn(f'id="{dom_id}"', html)
        self.assertIn("data-grant-preset=", html)
        self.assertIn("function buildLineDiff(", js)
        self.assertIn("function applyGrantPreset(", js)

        # Quick grant preset must NOT mutate #excerpt
        preset_start = js.index("function applyGrantPreset(")
        preset_end = js.index("\n }\n", preset_start)
        preset_body = js[preset_start:preset_end]
        self.assertNotIn("excerpt", preset_body)

        # Zero browser storage APIs in app.js
        for forbidden in ("localStorage", "sessionStorage", "document.cookie", "indexedDB"):
            self.assertNotIn(forbidden, js)


if __name__ == "__main__":
    unittest.main()
