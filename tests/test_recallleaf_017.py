"""RecallLeaf 0.1.7 security and archive-authenticity regression suite.

Covers all 3 P1 tracks and 6 P2 fixes using 100% fictional synthetic fixtures:
- P1-1 Safe Rollback:
  * Never resurrect revoked master/scoped tokens, grants, note_grants, or write/import flags
  * Preserve live kill_switch=1 across rollback
  * Exclusive offline lock refusing restore while MemoryHTTPServer or CloudAgentGatewayServer runs
  * Archive identity (archive_id) isolation for sibling databases in the same directory
  * Fail-closed trusted manifest v2 verification (missing/tampered manifest, unregistered file, wrong --archive-id)
  * 30-snapshot pruning protecting the restore target snapshot
- P1-2 Least Privilege:
  * Strictly orthogonal scoped tokens (brief, read, import, notes_read, notes_write)
  * read-only token blocked from brief, notes_list, notes_read, notes_write, import across REST, local MCP, gateway MCP
  * brief-only token excludes handoff_notes unless notes_read is also granted
  * Committed scope_denied audit rows
- P1-3 Archive Authenticity:
  * Cross-source same thread_key never merges (cross_source_conflict + source_filter_required)
  * Same-source duplicate/conflict detection for external_id and (thread_key, sequence_no) -> HTTP 409
  * Honest 3-axis evidence verification (bytes_status, quote_status, locator_status)
- P2 Hardening & UX:
  * Gateway 401/pre-check and local /mcp pre-check audit persistence
  * Batch review expected_versions, partial/stale/missing reporting, and 404 on missing import_batch_id
  * On-demand owner-only /owner/snapshots/restore-command without leaking db_path in /owner/state
  * Retracted batch idempotency replay rejected (409 + batch_retracted audit)
  * Cross-DB portable evidence via auto-enriched original_sha256 + sha256_portable fallback
  * Honest grant/note-grant confirmation modals and UI invariants
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

import public_memory
from public_memory import gateway as gateway_mod
from public_memory import importer as importer_mod
from public_memory import server as server_mod
from public_memory import snapshot as snapshot_mod
from public_memory import store as store_mod
from public_memory.jwt_auth import sign_hs256_jwt
import recallleaf

REPO_ROOT = Path(__file__).resolve().parent.parent


def _http_json(
    port: int,
    method: str,
    path: str,
    body: dict | None = None,
    headers: dict | None = None,
) -> tuple[int, dict | None]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        req_headers = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
            req_headers["Content-Length"] = str(len(payload))
        conn.request(method, path, body=payload, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read()
        parsed = json.loads(raw.decode("utf-8")) if raw else None
        return resp.status, parsed
    finally:
        conn.close()


def _start_server(db_path: Path):
    srv = server_mod.MemoryHTTPServer(db_path, 0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, t


def _stop_server(srv, thread=None):
    srv.shutdown()
    if thread is not None:
        thread.join(timeout=2)
    srv.server_close()


def _split_cli_command(command: str, *, windows: bool | None = None) -> list[str]:
    """Parse a shell command line into argv tokens, properly unquoting Windows CRT arguments."""
    use_windows = (os.name == "nt") if windows is None else windows
    if not use_windows:
        return shlex.split(command, posix=True)
    args = []
    i = 0
    n = len(command)
    while i < n:
        while i < n and command[i] in (" ", "\t"):
            i += 1
        if i >= n:
            break
        buf = []
        in_quotes = False
        while i < n:
            ch = command[i]
            if ch == "\\":
                bs = 0
                while i < n and command[i] == "\\":
                    bs += 1
                    i += 1
                if i < n and command[i] == '"':
                    buf.append("\\" * (bs // 2))
                    if bs % 2 == 1:
                        buf.append('"')
                    else:
                        if in_quotes and i + 1 < n and command[i + 1] == '"':
                            buf.append('"')
                            i += 1
                        else:
                            in_quotes = not in_quotes
                    i += 1
                else:
                    buf.append("\\" * bs)
            elif ch == '"':
                if in_quotes and i + 1 < n and command[i + 1] == '"':
                    buf.append('"')
                    i += 2
                else:
                    in_quotes = not in_quotes
                    i += 1
            elif ch in (" ", "\t") and not in_quotes:
                break
            else:
                buf.append(ch)
                i += 1
        args.append("".join(buf))
    return args


class TestP1SafeRollback(unittest.TestCase):
    """P1-1: Offline exclusive rollback, zero credential resurrection, archive_id binding, trusted manifest."""

    def test_restore_never_resurrects_revoked_tokens_grants_or_write_flags(self):
        with tempfile.TemporaryDirectory(prefix="rl017-no-resurrect-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            st = store_mod.MemoryStore(db_path)

            r1 = st.create("快照前虚构记录", "仅用于验证回退不复活权限的虚构档案。", ["虚构"])
            a1 = st.create_agent("虚构助手-甲", trust_zone="cloud_remote", purpose="测试回退")
            a2 = st.create_agent("虚构助手-乙", trust_zone="local_stdio", purpose="测试交接")
            st.set_import_permission(a1["id"], True)
            st.set_notes_permission(a1["id"], True)
            st.update_agent_policy(a1["id"], allow_remote_import=True, allow_remote_notes=True)
            st.grant(a1["id"], r1["id"], "允许甲看到的虚构摘要。", expected_version=1, brief_slot="active")
            note = st.agent_write_note(a1["token"], "handoff", "虚构交接手记", "给乙看的虚构交接正文。")
            st.grant_note(a2["id"], note["id"], "乙可读的虚构手记摘要。", expected_version=1, include_in_brief=True)
            scoped = st.create_scoped_token(
                a1["id"],
                scopes=["brief", "read", "notes_read", "notes_write", "import"],
                ttl_minutes=120,
            )

            # Take snapshot while everything is active and granted
            snap = snapshot_mod.create_snapshot(
                db_path, reason="manual", note="全权限期快照", archive_id=st.get_archive_id()
            )

            # Owner later revokes a1 and turns on kill switch
            st.revoke_agent(a1["id"])
            st.set_kill_switch(True)
            with self.assertRaises(PermissionError):
                st.startup_brief(a1["token"])
            with self.assertRaises(PermissionError):
                st.startup_brief(scoped["token"])

            # Create a second record that should disappear upon restore
            st.create("快照后误写记录", "回退后应消失。", ["误操作"])

            # Offline restore of snap
            res = snapshot_mod.restore_snapshot(db_path, snap["id"])
            self.assertTrue(res["ok"])
            self.assertEqual(res["restored_id"], snap["id"])
            self.assertGreaterEqual(res["neutralized"]["agents_revoked"], 2)
            self.assertGreaterEqual(res["neutralized"]["scoped_tokens_revoked"], 1)
            self.assertEqual(res["neutralized"]["grants_cleared"], 1)
            self.assertEqual(res["neutralized"]["note_grants_cleared"], 1)
            self.assertTrue(res["neutralized"]["kill_switch_preserved"])

            # Re-open live server and verify NOTHING was resurrected
            srv, _ = _start_server(db_path)
            try:
                recs = srv.store.list_records()
                self.assertEqual([r["id"] for r in recs], [r1["id"]])

                # Live kill_switch=1 preserved
                self.assertTrue(srv.store.get_kill_switch()["paused"])
                # Even if owner disables kill_switch, ALL old tokens and grants remain dead
                srv.store.set_kill_switch(False)

                for bad_tok in (a1["token"], a2["token"], scoped["token"]):
                    for path in (
                        "/v1/memory/brief",
                        f"/v1/memory/item/{r1['id']}",
                        "/v1/memory/search?q=%E8%99%9A%E6%9E%84",
                        "/v1/notes",
                    ):
                        code, _ = _http_json(
                            srv.server_port,
                            "GET",
                            path,
                            headers={"Authorization": f"Bearer {bad_tok}"},
                        )
                        self.assertEqual(code, 403, f"expected 403 on {path} after restore")

                # Grants & note_grants cleared, write/import/remote flags zeroed
                self.assertEqual(srv.store.list_grants(), [])
                self.assertEqual(srv.store.list_note_grants(), [])
                for ag in srv.store.list_agents():
                    self.assertTrue(ag["revoked"])
                    self.assertFalse(ag["can_import"])
                    self.assertFalse(ag["can_write_notes"])
                    self.assertFalse(ag["allow_remote_import"])
                    self.assertFalse(ag["allow_remote_notes"])

                actions = [ev["action"] for ev in srv.store.audit_log(limit=20)]
                self.assertIn("snapshot.restore", actions)
            finally:
                _stop_server(srv)

    def test_restore_refused_while_server_or_gateway_running(self):
        with tempfile.TemporaryDirectory(prefix="rl017-lock-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            st = store_mod.MemoryStore(db_path)
            st.create("锁测试虚构记录", "验证在线服务持有锁时拒绝离线恢复。", ["锁测试"])
            snap = snapshot_mod.create_snapshot(db_path, reason="manual", archive_id=st.get_archive_id())

            # 1) Active MemoryHTTPServer blocks both Python API and CLI restore
            srv, _ = _start_server(db_path)
            try:
                with self.assertRaises(snapshot_mod.DatabaseInUseError):
                    snapshot_mod.restore_snapshot(db_path, snap["id"])
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "public_memory.snapshot",
                        "restore",
                        snap["id"],
                        "--data",
                        str(db_path),
                        "--yes",
                    ],
                    cwd=str(REPO_ROOT),
                    env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=15,
                )
                self.assertNotEqual(proc.returncode, 0)
            finally:
                _stop_server(srv)

            # 2) Active CloudAgentGatewayServer also blocks restore
            gw = gateway_mod.CloudAgentGatewayServer(db_path, "127.0.0.1", 0)
            gt = threading.Thread(target=gw.serve_forever, daemon=True)
            gt.start()
            try:
                with self.assertRaises(snapshot_mod.DatabaseInUseError):
                    snapshot_mod.restore_snapshot(db_path, snap["id"])
            finally:
                gw.shutdown()
                gw.server_close()

            # 3) Once both services are stopped, offline restore succeeds
            res = snapshot_mod.restore_snapshot(db_path, snap["id"])
            self.assertTrue(res["ok"])

    def test_cross_database_same_directory_isolation_and_archive_id_binding(self):
        with tempfile.TemporaryDirectory(prefix="rl017-ab-iso-") as tmp:
            base = Path(tmp)
            db_a = base / "alpha.sqlite3"
            db_b = base / "beta.sqlite3"

            st_a = store_mod.MemoryStore(db_a)
            st_b = store_mod.MemoryStore(db_b)
            aid_a = st_a.get_archive_id()
            aid_b = st_b.get_archive_id()
            self.assertNotEqual(aid_a, aid_b)

            st_a.create("档案库A虚构记录", "属于档案库A。", ["A"])
            st_b.create("档案库B虚构记录", "属于档案库B。", ["B"])

            snap_a = snapshot_mod.create_snapshot(db_a, reason="manual", note="A快照", archive_id=aid_a)
            snap_b = snapshot_mod.create_snapshot(db_b, reason="manual", note="B快照", archive_id=aid_b)

            # Snapshots live in separate archive_id subdirectories
            dir_a = snapshot_mod.snapshot_dir_for_db(db_a)
            dir_b = snapshot_mod.snapshot_dir_for_db(db_b)
            self.assertNotEqual(dir_a, dir_b)
            self.assertEqual(dir_a.name, aid_a)
            self.assertEqual(dir_b.name, aid_b)

            # Direct cross-DB verify/restore fails
            ver_cross = snapshot_mod.verify_snapshot(db_b, snap_a["id"])
            self.assertFalse(ver_cross["ok"])
            with self.assertRaises(ValueError):
                snapshot_mod.restore_snapshot(db_b, snap_a["id"])

            # Even if an attacker copies A's .sqlite3 into B's folder and injects it into B's manifest,
            # internal archive_id inside the snapshot DB disagrees with B's archive_id -> refused!
            shutil.copy2(dir_a / f"{snap_a['id']}.sqlite3", dir_b / f"{snap_a['id']}.sqlite3")
            manifest_b_path = dir_b / "manifest.json"
            manifest_b = json.loads(manifest_b_path.read_text("utf-8"))
            forged = dict(snap_a)
            forged["archive_id"] = aid_b
            manifest_b["snapshots"].insert(0, forged)
            manifest_b_path.write_text(json.dumps(manifest_b, ensure_ascii=False, indent=2), encoding="utf-8")

            ver_forged = snapshot_mod.verify_snapshot(db_b, snap_a["id"])
            self.assertFalse(ver_forged["ok"])
            self.assertFalse(ver_forged["archive_id_match"])
            with self.assertRaises(ValueError):
                snapshot_mod.restore_snapshot(db_b, snap_a["id"])

            # Passing mismatched --archive-id via CLI fails closed
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "public_memory.snapshot",
                    "restore",
                    snap_b["id"],
                    "--data",
                    str(db_b),
                    "--archive-id",
                    aid_a,
                    "--yes",
                ],
                cwd=str(REPO_ROOT),
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(store_mod.MemoryStore(db_b).list_records()[0]["title"], "档案库B虚构记录")

    def test_missing_manifest_unregistered_file_and_30_snapshot_prune_protection(self):
        with tempfile.TemporaryDirectory(prefix="rl017-manifest-prune-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            st = store_mod.MemoryStore(db_path)
            aid = st.get_archive_id()
            r0 = st.create("最早目标虚构记录", "必须在满30份剪枝时仍受保护。", ["保护"])
            target_snap = snapshot_mod.create_snapshot(db_path, reason="manual", note="target-0", archive_id=aid)

            # Create 29 more snapshots so total reaches cap (30)
            st.create("后续新增记录", "填满30份快照上限。", ["填充"])
            for idx in range(1, 30):
                snapshot_mod.create_snapshot(db_path, reason="manual", note=f"fill-{idx}", archive_id=aid)
            self.assertEqual(len(snapshot_mod.list_snapshots(db_path)), 30)

            # Restoring the OLDEST snapshot (target_snap) while at 30 cap must NOT prune target_snap
            res = snapshot_mod.restore_snapshot(db_path, target_snap["id"])
            self.assertTrue(res["ok"])
            self.assertEqual(res["restored_id"], target_snap["id"])
            self.assertEqual([r["id"] for r in store_mod.MemoryStore(db_path).list_records()], [r0["id"]])

            # Missing manifest fails closed on verify and restore
            snap_dir = snapshot_mod.snapshot_dir_for_db(db_path)
            manifest_path = snap_dir / "manifest.json"
            manifest_backup = manifest_path.read_bytes()
            manifest_path.unlink()
            ver_missing = snapshot_mod.verify_snapshot(db_path, target_snap["id"])
            self.assertFalse(ver_missing["ok"])
            self.assertFalse(ver_missing["manifest_ok"])
            with self.assertRaises(ValueError):
                snapshot_mod.restore_snapshot(db_path, target_snap["id"])

            # Restore manifest, then drop an unregistered .sqlite3 file -> must refuse
            manifest_path.write_bytes(manifest_backup)
            rogue_id = "20260101T000000Z-manual-deadbeef"
            shutil.copy2(db_path, snap_dir / f"{rogue_id}.sqlite3")
            ver_rogue = snapshot_mod.verify_snapshot(db_path, rogue_id)
            self.assertFalse(ver_rogue["ok"])
            self.assertFalse(ver_rogue["manifest_ok"])


class TestP1LeastPrivilege(unittest.TestCase):
    """P1-2: Strictly orthogonal scoped token enforcement across REST, local MCP, and cloud gateway."""

    def test_orthogonal_scopes_read_brief_notes_and_import(self):
        with tempfile.TemporaryDirectory(prefix="rl017-scopes-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv, _ = _start_server(db_path)
            gw = gateway_mod.CloudAgentGatewayServer(db_path, "127.0.0.1", 0)
            gt = threading.Thread(target=gw.serve_forever, daemon=True)
            gt.start()
            try:
                st = srv.store
                r1 = st.create("作用域测试虚构记录", "仅授权摘要应按作用域隔离。", ["作用域"])
                a_writer = st.create_agent("作者助手", trust_zone="local_stdio")
                a_cloud = st.create_agent("云端窄权助手", trust_zone="cloud_remote")
                st.set_notes_permission(a_writer["id"], True)
                st.set_notes_permission(a_cloud["id"], True)
                st.set_import_permission(a_cloud["id"], True)
                st.update_agent_policy(a_cloud["id"], allow_remote_import=True, allow_remote_notes=True)

                g_cloud = st.grant(a_cloud["id"], r1["id"], "虚构工作偏好摘要。", expected_version=1, brief_slot="active")
                own_note = st.agent_write_note(a_cloud["token"], "reflection", "云端自写手记", "自写手记正文。")
                peer_note = st.agent_write_note(a_writer["token"], "handoff", "跨助手交接手记", "请转交给云端助手。")
                st.grant_note(a_cloud["id"], peer_note["id"], "跨助手交接摘要。", expected_version=1, include_in_brief=True)

                tok_read = st.create_scoped_token(a_cloud["id"], scopes=["read"], ttl_minutes=60)["token"]
                tok_brief = st.create_scoped_token(a_cloud["id"], scopes=["brief"], ttl_minutes=60)["token"]
                tok_brief_notes = st.create_scoped_token(
                    a_cloud["id"], scopes=["brief", "notes_read"], ttl_minutes=60
                )["token"]
                tok_notes_write = st.create_scoped_token(
                    a_cloud["id"], scopes=["notes_write"], ttl_minutes=60
                )["token"]
                tok_import = st.create_scoped_token(a_cloud["id"], scopes=["import"], ttl_minutes=60)["token"]

                # 1) read-only token: memory/item & memory/search OK; brief, notes_list, notes_read, notes_write, import ALL 403
                code, _ = _http_json(
                    srv.server_port,
                    "GET",
                    f"/v1/memory/item/{g_cloud}",
                    headers={"Authorization": f"Bearer {tok_read}"},
                )
                self.assertEqual(code, 200)
                code, _ = _http_json(
                    srv.server_port,
                    "GET",
                    "/v1/memory/search?q=%E5%81%8F%E5%A5%BD",
                    headers={"Authorization": f"Bearer {tok_read}"},
                )
                self.assertEqual(code, 200)
                for forbidden_path in (
                    "/v1/memory/brief",
                    "/v1/notes",
                    f"/v1/notes/item/{own_note['id']}",
                    f"/v1/notes/item/{peer_note['id']}",
                ):
                    c_local, _ = _http_json(
                        srv.server_port,
                        "GET",
                        forbidden_path,
                        headers={"Authorization": f"Bearer {tok_read}"},
                    )
                    self.assertEqual(c_local, 403, f"local {forbidden_path} must reject read-only token")
                    c_gw, _ = _http_json(
                        gw.server_port,
                        "GET",
                        forbidden_path,
                        headers={"Authorization": f"Bearer {tok_read}"},
                    )
                    self.assertEqual(c_gw, 403, f"gateway {forbidden_path} must reject read-only token")

                # Local MCP & Gateway MCP with read-only token calling memory_brief / memory_list_notes -> error
                for target_port in (srv.server_port, gw.server_port):
                    for tool_name in ("memory_brief", "memory_list_notes"):
                        c_mcp, m_body = _http_json(
                            target_port,
                            "POST",
                            "/mcp",
                            {
                                "jsonrpc": "2.0",
                                "id": 1,
                                "method": "tools/call",
                                "params": {"name": tool_name, "arguments": {}},
                            },
                            headers={"Authorization": f"Bearer {tok_read}"},
                        )
                        self.assertEqual(c_mcp, 200)
                        self.assertTrue(m_body.get("result", {}).get("isError") or "error" in m_body)

                # 2) brief-only token: brief succeeds WITHOUT handoff_notes; read/search/notes all 403
                c_b, b_body = _http_json(
                    gw.server_port, "GET", "/v1/memory/brief", headers={"Authorization": f"Bearer {tok_brief}"}
                )
                self.assertEqual(c_b, 200)
                self.assertEqual(len(b_body["sections"]["active"]), 1)
                self.assertEqual(b_body["handoff_notes"], [])
                c_r, _ = _http_json(
                    gw.server_port,
                    "GET",
                    f"/v1/memory/item/{g_cloud}",
                    headers={"Authorization": f"Bearer {tok_brief}"},
                )
                self.assertEqual(c_r, 403)
                c_n, _ = _http_json(
                    gw.server_port, "GET", "/v1/notes", headers={"Authorization": f"Bearer {tok_brief}"}
                )
                self.assertEqual(c_n, 403)

                # 3) brief + notes_read token: brief INCLUDES handoff_notes; notes_list OK; read/notes_write 403
                c_bn, bn_body = _http_json(
                    gw.server_port,
                    "GET",
                    "/v1/memory/brief",
                    headers={"Authorization": f"Bearer {tok_brief_notes}"},
                )
                self.assertEqual(c_bn, 200)
                self.assertEqual(len(bn_body["handoff_notes"]), 1)
                c_nl, _ = _http_json(
                    gw.server_port, "GET", "/v1/notes", headers={"Authorization": f"Bearer {tok_brief_notes}"}
                )
                self.assertEqual(c_nl, 200)
                c_nw, _ = _http_json(
                    gw.server_port,
                    "POST",
                    "/v1/notes",
                    {"note_type": "reflection", "title": "越权写入", "body": "应被拒绝"},
                    headers={"Authorization": f"Bearer {tok_brief_notes}"},
                )
                self.assertEqual(c_nw, 403)

                # 4) notes_write-only token: write OK, read notes/brief/read/import 403
                c_w, _ = _http_json(
                    gw.server_port,
                    "POST",
                    "/v1/notes",
                    {"note_type": "suggestion", "title": "合法手记写入", "body": "仅持有 notes_write 时允许写入。"},
                    headers={"Authorization": f"Bearer {tok_notes_write}"},
                )
                self.assertEqual(c_w, 200)
                c_wl, _ = _http_json(
                    gw.server_port, "GET", "/v1/notes", headers={"Authorization": f"Bearer {tok_notes_write}"}
                )
                self.assertEqual(c_wl, 403)
                c_wr, _ = _http_json(
                    gw.server_port,
                    "GET",
                    f"/v1/memory/item/{g_cloud}",
                    headers={"Authorization": f"Bearer {tok_notes_write}"},
                )
                self.assertEqual(c_wr, 403)

                # 5) import-only token: import OK, read/brief/notes 403
                c_imp, _ = _http_json(
                    gw.server_port,
                    "POST",
                    "/v1/memory/import",
                    {
                        "filename": "scoped-import.txt",
                        "mode": "text",
                        "data_b64": base64.b64encode("仅含 import 作用域的合法导入。".encode("utf-8")).decode("ascii"),
                    },
                    headers={"Authorization": f"Bearer {tok_import}"},
                )
                self.assertEqual(c_imp, 200)
                c_imp_r, _ = _http_json(
                    gw.server_port,
                    "GET",
                    f"/v1/memory/item/{g_cloud}",
                    headers={"Authorization": f"Bearer {tok_import}"},
                )
                self.assertEqual(c_imp_r, 403)

                # Verify scope_denied audit entries persisted
                outcomes = [ev["outcome"] for ev in st.audit_log(limit=60)]
                self.assertIn("scope_denied", outcomes)
            finally:
                gw.shutdown()
                gw.server_close()
                _stop_server(srv)


class TestP1ArchiveAuthenticity(unittest.TestCase):
    """P1-3: Cross-source thread isolation, same-source conflict detection (409), 3-axis evidence verification."""

    def test_cross_source_same_thread_key_never_merges_and_filters_cleanly(self):
        with tempfile.TemporaryDirectory(prefix="rl017-thread-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv, _ = _start_server(db_path)
            owner_hdr = {"X-Owner-Token": srv.owner_token}
            try:
                srv.store.create(
                    "来源A片段1",
                    "来源A的第一段虚构内容。",
                    ["虚构"],
                    provenance={"source_name": "虚构聊天导出A", "source_type": "chat", "source_conversation_ref": "conv-a"},
                    continuity={"thread_key": "shared-thread", "sequence_no": 1},
                )
                srv.store.create(
                    "来源B片段1",
                    "来源B的第一段虚构内容。",
                    ["虚构"],
                    provenance={"source_name": "虚构笔记导出B", "source_type": "md", "source_conversation_ref": "conv-b"},
                    continuity={"thread_key": "shared-thread", "sequence_no": 1},
                )

                # Unfiltered query MUST detect cross-source conflict and refuse to merge
                code, body = _http_json(srv.server_port, "GET", "/owner/thread?thread_key=shared-thread", headers=owner_hdr)
                self.assertEqual(code, 200)
                self.assertTrue(body["cross_source_conflict"])
                self.assertTrue(body["source_filter_required"])
                self.assertEqual(body["records"], [])
                self.assertEqual(len(body["sources"]), 2)

                # Filtered query returns ONLY source A
                code_a, body_a = _http_json(
                    srv.server_port,
                    "GET",
                    "/owner/thread?thread_key=shared-thread&source_name=%E8%99%9A%E6%9E%84%E8%81%8A%E5%A4%A9%E5%AF%BC%E5%87%BAA&source_type=chat",
                    headers=owner_hdr,
                )
                self.assertEqual(code_a, 200)
                self.assertFalse(body_a["cross_source_conflict"])
                self.assertEqual(len(body_a["records"]), 1)
                self.assertEqual(body_a["records"][0]["title"], "来源A片段1")
            finally:
                _stop_server(srv)

    def test_same_source_duplicate_and_conflict_detection_returns_409(self):
        with tempfile.TemporaryDirectory(prefix="rl017-conflict-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv, _ = _start_server(db_path)
            owner_hdr = {"X-Owner-Token": srv.owner_token}
            try:
                agent = srv.store.create_agent("导入助手", trust_zone="local_stdio")
                srv.store.set_import_permission(agent["id"], True)

                rec_base = {
                    "title": "虚构对话第1条",
                    "body": "这是原始虚构消息正文。",
                    "provenance": {"source_name": "虚构对话档", "source_type": "chat", "external_id": "msg-001"},
                    "continuity": {"thread_key": "chat-01", "sequence_no": 1},
                }
                payload_1 = json.dumps({"schema_version": 1, "records": [rec_base]}, ensure_ascii=False).encode("utf-8")
                c1, _ = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/import",
                    {"filename": "first.json", "mode": "records", "data_b64": base64.b64encode(payload_1).decode("ascii")},
                    headers=owner_hdr,
                )
                self.assertEqual(c1, 200)

                # 1) Exact duplicate external_id from same source -> 409 duplicate_external_id
                c_dup, e_dup = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/import",
                    {"filename": "dup.json", "mode": "records", "data_b64": base64.b64encode(payload_1).decode("ascii")},
                    headers=owner_hdr,
                )
                self.assertEqual(c_dup, 409)
                self.assertEqual(e_dup.get("conflict_type"), "duplicate_external_id")

                # 2) Same external_id with modified content:
                #    - Owner /owner/import receives 409 conflict_external_id with details
                #    - Agent /v1/memory/import gets zero-oracle 200 (no existence/content leak),
                #      and owner audit/state records the conflict privately
                rec_mod = dict(rec_base, body="被篡改后的虚构消息正文。")
                payload_mod = json.dumps({"schema_version": 1, "records": [rec_mod]}, ensure_ascii=False).encode("utf-8")
                c_conf, e_conf = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/import",
                    {"filename": "conf.json", "mode": "records", "data_b64": base64.b64encode(payload_mod).decode("ascii")},
                    headers=owner_hdr,
                )
                self.assertEqual(c_conf, 409)
                self.assertEqual(e_conf.get("conflict_type"), "conflict_external_id")

                c_ag_conf, ag_resp = _http_json(
                    srv.server_port,
                    "POST",
                    "/v1/memory/import",
                    {"filename": "conf.json", "mode": "records", "data_b64": base64.b64encode(payload_mod).decode("ascii")},
                    headers={"Authorization": f"Bearer {agent['token']}"},
                )
                self.assertEqual(c_ag_conf, 200)
                self.assertEqual(ag_resp, {"imported": 1})
                owner_conflict_audits = [
                    ev for ev in srv.store.audit_log(limit=20)
                    if ev["action"] == "record.import.conflict" and ev["outcome"] == "conflict_external_id"
                ]
                self.assertEqual(len(owner_conflict_audits), 1)

                # 3) Same source + same (thread_key, sequence_no) with new external_id -> 409 conflict_thread_sequence
                rec_seq = {
                    "title": "序号撞车",
                    "body": "序号1但内容不同。",
                    "provenance": {"source_name": "虚构对话档", "source_type": "chat", "external_id": "msg-002"},
                    "continuity": {"thread_key": "chat-01", "sequence_no": 1},
                }
                payload_seq = json.dumps({"schema_version": 1, "records": [rec_seq]}, ensure_ascii=False).encode("utf-8")
                c_seq, e_seq = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/import",
                    {"filename": "seq.json", "mode": "records", "data_b64": base64.b64encode(payload_seq).decode("ascii")},
                    headers=owner_hdr,
                )
                self.assertEqual(c_seq, 409)
                self.assertEqual(e_seq.get("conflict_type"), "conflict_thread_sequence")

                # 4) Different source with same external_id & sequence_no -> ALLOWED (200)
                rec_other = {
                    "title": "另一来源消息",
                    "body": "不同来源不冲突。",
                    "provenance": {"source_name": "另一虚构导出", "source_type": "chat", "external_id": "msg-001"},
                    "continuity": {"thread_key": "chat-01", "sequence_no": 1},
                }
                payload_other = json.dumps({"schema_version": 1, "records": [rec_other]}, ensure_ascii=False).encode("utf-8")
                c_ok, _ = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/import",
                    {"filename": "other.json", "mode": "records", "data_b64": base64.b64encode(payload_other).decode("ascii")},
                    headers=owner_hdr,
                )
                self.assertEqual(c_ok, 200)
            finally:
                _stop_server(srv)

    def test_three_axis_evidence_verification_honest_on_binary_and_locators(self):
        with tempfile.TemporaryDirectory(prefix="rl017-evidence-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            st = store_mod.MemoryStore(db_path)

            # 1) Non-UTF-8 binary attachment + source_quote MUST NOT return status="verified"
            bin_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR\xff\xfe\xfa\xfb"
            bin_sha = hashlib.sha256(bin_bytes).hexdigest()
            orig_bin = st.import_records(importer_mod.prepare_import("synthetic.dat", bin_bytes, "original"))[0]

            rec_bin_quote = st.create(
                "二进制原件含引句",
                "从二进制原件派生的记录。",
                ["原件"],
                evidence={"original_record_id": orig_bin["id"], "original_sha256": bin_sha, "source_quote": "无法在二进制核验的引句"},
            )
            v_bin_q = st.verify_evidence(rec_bin_quote["id"])
            self.assertEqual(v_bin_q["status"], "bytes_only_verified")
            self.assertEqual(v_bin_q["bytes_status"], "verified")
            self.assertEqual(v_bin_q["quote_status"], "unverifiable_binary")

            # Valid byte-range locator on binary without quote -> verified
            rec_bin_bytes_ok = st.create(
                "二进制合法字节区间",
                "定位前8字节。",
                ["原件"],
                evidence={"original_record_id": orig_bin["id"], "original_sha256": bin_sha, "locator": "bytes:0-8"},
            )
            v_bin_ok = st.verify_evidence(rec_bin_bytes_ok["id"])
            self.assertEqual(v_bin_ok["status"], "verified")
            self.assertEqual(v_bin_ok["locator_status"], "verified")

            # Out-of-bounds byte-range locator -> locator_mismatch
            rec_bin_bytes_bad = st.create(
                "二进制越界字节区间",
                "越界定位。",
                ["原件"],
                evidence={"original_record_id": orig_bin["id"], "original_sha256": bin_sha, "locator": "bytes:0-9999"},
            )
            v_bin_bad = st.verify_evidence(rec_bin_bytes_bad["id"])
            self.assertEqual(v_bin_bad["status"], "locator_mismatch")
            self.assertEqual(v_bin_bad["locator_status"], "mismatch")

            # 2) UTF-8 text attachment with valid/wrong/unrecognized locators
            txt_bytes = "第一行虚构标题\n第二行关键虚构原句在这里\n第三行收尾\n".encode("utf-8")
            txt_sha = hashlib.sha256(txt_bytes).hexdigest()
            orig_txt = st.import_records(importer_mod.prepare_import("note.txt", txt_bytes, "text"))[0]

            # Valid line locator containing quote (both L2-L2 and lines:2-2 syntax) -> verified
            rec_l_ok = st.create(
                "有效行定位",
                "摘要。",
                ["原件"],
                evidence={
                    "original_record_id": orig_txt["id"],
                    "original_sha256": txt_sha,
                    "locator": "L2-L2",
                    "source_quote": "第二行关键虚构原句在这里",
                },
            )
            v_l_ok = st.verify_evidence(rec_l_ok["id"])
            self.assertEqual(v_l_ok["status"], "verified")
            self.assertEqual(v_l_ok["bytes_status"], "verified")
            self.assertEqual(v_l_ok["quote_status"], "verified")
            self.assertEqual(v_l_ok["locator_status"], "verified")

            # Wrong line locator (quote is on L2, locator points to L1) -> locator_mismatch
            rec_l_wrong = st.create(
                "错位行定位",
                "摘要。",
                ["原件"],
                evidence={
                    "original_record_id": orig_txt["id"],
                    "original_sha256": txt_sha,
                    "locator": "L1-L1",
                    "source_quote": "第二行关键虚构原句在这里",
                },
            )
            v_l_wrong = st.verify_evidence(rec_l_wrong["id"])
            self.assertEqual(v_l_wrong["status"], "locator_mismatch")
            self.assertEqual(v_l_wrong["quote_status"], "verified")
            self.assertEqual(v_l_wrong["locator_status"], "mismatch")

            # Out-of-bounds line locator -> locator_mismatch
            rec_l_oob = st.create(
                "越界行定位",
                "摘要。",
                ["原件"],
                evidence={"original_record_id": orig_txt["id"], "original_sha256": txt_sha, "locator": "L50-L60"},
            )
            v_l_oob = st.verify_evidence(rec_l_oob["id"])
            self.assertEqual(v_l_oob["status"], "locator_mismatch")
            self.assertEqual(v_l_oob["locator_status"], "mismatch")

            # Unrecognized custom locator format -> bytes_only_verified (NEVER verified)
            rec_l_custom = st.create(
                "自定义定位",
                "摘要。",
                ["原件"],
                evidence={"original_record_id": orig_txt["id"], "original_sha256": txt_sha, "locator": "custom-anchor-xyz"},
            )
            v_l_custom = st.verify_evidence(rec_l_custom["id"])
            self.assertEqual(v_l_custom["status"], "bytes_only_verified")
            self.assertEqual(v_l_custom["locator_status"], "unverifiable_format")


class TestP2HardeningAndUX(unittest.TestCase):
    """P2-1 through P2-6 hardening and usability regression tests."""

    def test_p2_1_gateway_401_and_local_mcp_precheck_audits_persist(self):
        with tempfile.TemporaryDirectory(prefix="rl017-audit-persist-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv, _ = _start_server(db_path)
            jwt_secret = b"synthetic-017-jwt-signing-key-32bytes!"
            gw = gateway_mod.CloudAgentGatewayServer(
                db_path,
                "127.0.0.1",
                0,
                resource_url="https://gw.example.test/mcp",
                jwt_hs256_secret=jwt_secret,
                jwt_issuer="https://issuer.example.test",
            )
            gt = threading.Thread(target=gw.serve_forever, daemon=True)
            gt.start()
            try:
                # 1) Gateway missing bearer -> 401 + persisted audit
                c1, _ = _http_json(gw.server_port, "GET", "/v1/memory/brief")
                self.assertEqual(c1, 401)
                # 2) Gateway bad JWT -> 401 + persisted audit
                bad_jwt = sign_hs256_jwt(
                    {"sub": "fake", "iss": "https://wrong.example.test", "aud": "https://gw.example.test/mcp", "exp": 9999999999},
                    b"wrong-secret-padding-to-32-bytes-minimum!!",
                )
                c2, _ = _http_json(gw.server_port, "GET", "/v1/memory/brief", headers={"Authorization": f"Bearer {bad_jwt}"})
                self.assertEqual(c2, 401)
                # 3) Gateway unknown token -> 401/403 + persisted audit
                c3, _ = _http_json(
                    gw.server_port,
                    "GET",
                    "/v1/memory/brief",
                    headers={"Authorization": "Bearer rl_invalid_token_value"},
                )
                self.assertIn(c3, (401, 403))
                # 4) Local /mcp missing bearer -> 403/401 + persisted audit
                c4, _ = _http_json(srv.server_port, "POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
                self.assertIn(c4, (401, 403))
                # 5) Local /mcp paused kill switch -> 403 + persisted audit
                ag = srv.store.create_agent("本地熔断测试助手", trust_zone="local_stdio")
                srv.store.set_kill_switch(True)
                c5, _ = _http_json(
                    srv.server_port,
                    "POST",
                    "/mcp",
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
                    headers={"Authorization": f"Bearer {ag['token']}"},
                )
                self.assertEqual(c5, 403)

                logs = srv.store.audit_log(limit=40)
                pairs = {(ev["action"], ev["outcome"]) for ev in logs}
                self.assertIn(("gateway.auth", "missing_bearer"), pairs)
                self.assertIn(("gateway.auth", "invalid_jwt"), pairs)
                self.assertIn(("agent.mcp", "missing_bearer"), pairs)
                self.assertIn(("agent.mcp", "paused"), pairs)
            finally:
                gw.shutdown()
                gw.server_close()
                _stop_server(srv)

    def test_p2_3_batch_review_expected_versions_partial_and_missing_batch_404(self):
        with tempfile.TemporaryDirectory(prefix="rl017-batch-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv, _ = _start_server(db_path)
            owner_hdr = {"X-Owner-Token": srv.owner_token}
            try:
                # Non-existent import_batch_id returns 404 (not silent 200 with 0)
                c_404, _ = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/records/review-batch",
                    {"import_batch_id": "nonexistent-batch-id", "status": "confirmed"},
                    headers=owner_hdr,
                )
                self.assertEqual(c_404, 404)

                # Create pending records via agent import
                ag = srv.store.create_agent("批量导入助手")
                srv.store.set_import_permission(ag["id"], True)
                imp_count = srv.store.agent_import_records(
                    ag["token"],
                    importer_mod.prepare_import(
                        "batch.json",
                        json.dumps(
                            {
                                "schema_version": 1,
                                "records": [
                                    {"title": "待审1", "body": "内容1"},
                                    {"title": "待审2", "body": "内容2"},
                                ],
                            },
                            ensure_ascii=False,
                        ).encode("utf-8"),
                        "records",
                    ),
                )
                self.assertEqual(imp_count, 2)
                batch_rows = [r for r in srv.store.list_records() if r.get("imported_by_agent_id") == ag["id"]]
                self.assertEqual(len(batch_rows), 2)
                by_title = {r["title"]: r["id"] for r in batch_rows}
                r1_id, r2_id = by_title["待审1"], by_title["待审2"]
                # Owner edits r2, bumping its version from 1 -> 2
                srv.store.update(r2_id, "待审2-已修改", "修改后正文", [], expected_version=1)

                c_part, res = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/records/review-batch",
                    {
                        "record_ids": [r1_id, r2_id, "missing-id-999"],
                        "status": "confirmed",
                        "expected_versions": {r1_id: 1, r2_id: 1},
                    },
                    headers=owner_hdr,
                )
                self.assertEqual(c_part, 200)
                self.assertTrue(res["partial"])
                self.assertEqual(res["status"], "confirmed")
                self.assertEqual(res["updated"], 1)
                self.assertEqual(res["stale_ids"], [r2_id])
                self.assertEqual(res["missing_ids"], ["missing-id-999"])
                self.assertEqual(res["record_ids"], [r1_id])
                batch_audits = {(ev["action"], ev["outcome"]) for ev in srv.store.audit_log(limit=10)}
                self.assertIn(("record.review.batch", "partial"), batch_audits)
            finally:
                _stop_server(srv)

    def test_p2_4_owner_restore_command_on_demand_without_leaking_db_path_in_state(self):
        with tempfile.TemporaryDirectory(prefix="rl017-rcmd-") as tmp:
            db_path = Path(tmp) / "custom_archive.sqlite3"
            srv, _ = _start_server(db_path)
            owner_hdr = {"X-Owner-Token": srv.owner_token}
            try:
                srv.store.create("回退命令虚构记录", "验证精确回退命令。", ["快照"])
                c_cr, snap = _http_json(
                    srv.server_port, "POST", "/owner/snapshots/create", {"note": "命令测试"}, headers=owner_hdr
                )
                self.assertEqual(c_cr, 200)

                # /owner/state NEVER leaks db_path or temp dir, but includes archive_id
                c_st, st_body = _http_json(srv.server_port, "GET", "/owner/state", headers=owner_hdr)
                self.assertEqual(c_st, 200)
                self.assertEqual(st_body["runtime"]["archive_id"], srv.store.get_archive_id())
                self.assertFalse(st_body["runtime"]["uses_default_db"])
                self.assertNotIn(str(db_path), json.dumps(st_body))
                self.assertNotIn(str(db_path.parent), json.dumps(st_body))

                # Unauthenticated restore-command request is rejected (403)
                c_unauth, _ = _http_json(srv.server_port, "GET", f"/owner/snapshots/restore-command?id={snap['id']}")
                self.assertIn(c_unauth, (401, 403))

                # Authenticated owner gets exact active --data and --archive-id command
                c_cmd, cmd_body = _http_json(
                    srv.server_port,
                    "GET",
                    f"/owner/snapshots/restore-command?id={snap['id']}",
                    headers=owner_hdr,
                )
                self.assertEqual(c_cmd, 200)
                self.assertEqual(cmd_body["archive_id"], srv.store.get_archive_id())
                self.assertIn(str(db_path.resolve()), cmd_body["command"])
                self.assertIn(srv.store.get_archive_id(), cmd_body["command"])
                self.assertIn("--yes", cmd_body["command"])
                cmd_source = cmd_body["command_source"]
            finally:
                _stop_server(srv)

            # Execute returned command_source directly after shutting down server -> succeeds!
            argv = _split_cli_command(cmd_source)
            proc = subprocess.run(
                argv,
                cwd=str(REPO_ROOT),
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertTrue(out["ok"])
            self.assertEqual(out["restored_id"], snap["id"])

    def test_p2_5_retracted_batch_idempotency_replay_rejected(self):
        with tempfile.TemporaryDirectory(prefix="rl017-retract-") as tmp:
            db_path = Path(tmp) / "memory.sqlite3"
            srv, _ = _start_server(db_path)
            owner_hdr = {"X-Owner-Token": srv.owner_token}
            try:
                ag = srv.store.create_agent("重放测试助手")
                srv.store.set_import_permission(ag["id"], True)
                body = {
                    "filename": "retract-me.txt",
                    "mode": "text",
                    "data_b64": base64.b64encode("待撤销的虚构批次文本。".encode("utf-8")).decode("ascii"),
                    "idempotency_key": "idem-retract-017",
                }
                c1, r1 = _http_json(
                    srv.server_port,
                    "POST",
                    "/v1/memory/import",
                    body,
                    headers={"Authorization": f"Bearer {ag['token']}"},
                )
                self.assertEqual(c1, 200)
                self.assertEqual(r1["imported"], 1)
                owner_recs = srv.store.list_records()
                batch_id = owner_recs[0]["import_batch_id"]
                self.assertTrue(batch_id)

                # Owner retracts batch
                c_del, d_body = _http_json(
                    srv.server_port,
                    "POST",
                    "/owner/imports/delete-batch",
                    {"batch_id": batch_id},
                    headers=owner_hdr,
                )
                self.assertEqual(c_del, 200)
                self.assertEqual(d_body["deleted"], 1)

                # Agent retries with SAME idempotency key and SAME payload -> MUST be rejected 409!
                c2, e2 = _http_json(
                    srv.server_port,
                    "POST",
                    "/v1/memory/import",
                    body,
                    headers={"Authorization": f"Bearer {ag['token']}"},
                )
                self.assertEqual(c2, 409)
                self.assertIn("conflict", (e2 or {}).get("error", "").lower())
                outcomes = [ev["outcome"] for ev in srv.store.audit_log(limit=20)]
                self.assertIn("batch_retracted", outcomes)
            finally:
                _stop_server(srv)

    def test_p2_6_cross_db_portable_evidence_and_ui_confirmation_invariants(self):
        with tempfile.TemporaryDirectory(prefix="rl017-portable-") as tmp:
            base = Path(tmp)
            db1 = base / "source_db.sqlite3"
            db2 = base / "target_db.sqlite3"

            st1 = store_mod.MemoryStore(db1)
            raw_text = "跨库迁移虚构原件第一行\n跨库迁移核验关键引句\n".encode("utf-8")
            orig1 = st1.import_records(importer_mod.prepare_import("portable.txt", raw_text, "text"))[0]
            # Derived record ONLY specifies original_record_id (no explicit original_sha256)
            st1.create(
                "跨库派生记忆",
                "从原件整理的虚构记忆。",
                ["迁移"],
                evidence={
                    "original_record_id": orig1["id"],
                    "locator": "L2-L2",
                    "source_quote": "跨库迁移核验关键引句",
                },
            )

            exported = st1.export_records()
            derived_exp = next(r for r in exported["records"] if r["title"] == "跨库派生记忆")
            # export_records auto-enriched original_sha256 for cross-DB portability
            self.assertEqual(derived_exp["evidence"]["original_sha256"], hashlib.sha256(raw_text).hexdigest())

            # Import original attachment + derived record into brand-new DB2 (different record_ids!)
            st2 = store_mod.MemoryStore(db2)
            st2.import_records(importer_mod.prepare_import("portable.txt", raw_text, "text"))
            imported_derived = st2.import_records(
                importer_mod.prepare_import(
                    "exported.json",
                    json.dumps({"schema_version": 1, "records": [derived_exp]}, ensure_ascii=False).encode("utf-8"),
                    "records",
                )
            )[0]

            ver = st2.verify_evidence(imported_derived["id"])
            self.assertEqual(ver["status"], "verified")
            self.assertEqual(ver["resolved_by"], "sha256_portable")
            self.assertEqual(ver["bytes_status"], "verified")
            self.assertEqual(ver["quote_status"], "verified")
            self.assertEqual(ver["locator_status"], "verified")

            # Verify version alignment & UI honesty invariants
            self.assertEqual(public_memory.__version__, "0.6.1")
            self.assertEqual(recallleaf.__version__, "0.6.1")
            js = (REPO_ROOT / "public_memory" / "ui" / "app.js").read_text("utf-8")
            for needle in (
                "bytes_only_verified",
                "locator_mismatch",
                "三轴核验",
                "cross_source_conflict",
                "/owner/snapshots/restore-command?id=",
                "expected_versions",
                "出处标签：",
                "年月时间桶与记录性质：",
                "作者可见性：",
                "unverifiable_format",
            ):
                self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
