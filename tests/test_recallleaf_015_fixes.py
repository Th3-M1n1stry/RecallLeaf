"""RecallLeaf 0.1.5 synthetic regression suite for the 5 real-machine P1/P2 fixes.

Covers:
1. P1 #1: Exclusive loopback bind (SO_EXCLUSIVEADDRUSE on Windows, allow_reuse_address=False on nt),
   second instance rejection without disrupting first instance, and friendly exit code 2 on
   EADDRINUSE / 10048 / EACCES / WSAEACCES(10013) for both local server and cloud gateway.
2. P1 #2: Elimination of HTTP response header injection on both local /mcp and gateway /mcp
   (static allowlists for Mcp-Method / Mcp-Name, rejection of CR/LF/CTL, raw TCP header checks,
   defense-in-depth header emitter filtering, and gateway resource_url validation).
3. P2 #3: Source-mode Connect Wizard runtime metadata (no db_path or tokens), cwd-independent
   direct script execution of public_memory/mcp.py and recallleaf/mcp.py from unrelated cwd
   with stripped PYTHONPATH, --help/--check diagnostics, and WorkBuddy/Codex snippet invariants.
4. P2 #4: Strict idempotency payload-hash conflict detection (409 Conflict + MCP error +
   idempotency_conflict audit + legacy 0.1.x DB migration failing closed) for both
   import_idempotency and note_idempotency across REST, local MCP HTTP, gateway, and stdio MCP.
5. P2 #5: Cross-platform default_database testing without patching os.name + static guard
   ensuring no test module patches os.name.
"""
from __future__ import annotations

import base64
from contextlib import closing
import errno
import http.client
import io
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from public_memory import __version__ as PUBLIC_VERSION
from public_memory import gateway as gateway_mod
from public_memory import server as server_mod
from public_memory.gateway import CloudAgentGatewayServer
from public_memory.importer import prepare_import
from public_memory.server import MemoryHTTPServer, default_database
from public_memory.store import IdempotencyConflictError, MemoryStore

REPO_ROOT = Path(__file__).resolve().parents[1]


def _raw_http_post(host: str, port: int, path: str, headers: dict[str, str], body: bytes) -> tuple[str, bytes]:
    """Send a raw HTTP/1.1 POST over TCP and return (raw_header_text, body_bytes)."""
    lines = [
        f"POST {path} HTTP/1.1",
        f"Host: {host}:{port}",
        f"Content-Length: {len(body)}",
        "Connection: close",
    ]
    for k, v in headers.items():
        lines.append(f"{k}: {v}")
    request_bytes = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body
    with socket.create_connection((host, port), timeout=5) as sock:
        sock.sendall(request_bytes)
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    raw = b"".join(chunks)
    header_bytes, _, resp_body = raw.partition(b"\r\n\r\n")
    return header_bytes.decode("latin1", errors="replace"), resp_body


def _http_json(host: str, port: int, method: str, path: str, headers: dict[str, str], payload=None):
    body = None
    req_headers = dict(headers)
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read()
        data = json.loads(raw.decode("utf-8")) if raw else {}
        return resp.status, dict(resp.getheaders()), data
    finally:
        conn.close()


class _FakeWinSocket:
    def __init__(self):
        self.calls = []

    def setsockopt(self, level, optname, value):
        self.calls.append((level, optname, value))


class TestRecallLeaf015Fixes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="recallleaf-015-")
        self.db_path = Path(self.tmp.name) / "memory.sqlite3"
        self.servers = []

    def tearDown(self):
        for srv in reversed(self.servers):
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass
        self.tmp.cleanup()

    def _start_local_server(self, port: int = 0) -> MemoryHTTPServer:
        srv = MemoryHTTPServer(self.db_path, port=port)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.servers.append(srv)
        return srv

    def _start_gateway(self, port: int = 0, **kwargs) -> CloudAgentGatewayServer:
        srv = CloudAgentGatewayServer(
            self.db_path,
            host="127.0.0.1",
            port=port,
            resource_url=kwargs.pop("resource_url", "https://gateway.example.test"),
            **kwargs,
        )
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.servers.append(srv)
        return srv

    def _create_cloud_and_local_agents(self, srv: MemoryHTTPServer):
        local_agent = srv.store.create_agent("本地测试助手", trust_zone="local_stdio")
        srv.store.set_import_permission(local_agent["id"], True)
        srv.store.set_notes_permission(local_agent["id"], True)

        cloud_agent = srv.store.create_agent("云端测试助手", trust_zone="cloud_remote")
        srv.store.set_import_permission(cloud_agent["id"], True)
        srv.store.set_notes_permission(cloud_agent["id"], True)
        srv.store.update_agent_policy(
            cloud_agent["id"], allow_remote_import=True, allow_remote_notes=True
        )
        return local_agent, cloud_agent

    # ------------------------------------------------------------------
    # Fix 1 (P1): Exclusive loopback bind & 10013 friendly exit
    # ------------------------------------------------------------------
    def test_exclusive_bind_configures_windows_socket_option(self):
        self.assertEqual(PUBLIC_VERSION, "0.6.1")
        self.assertEqual(MemoryHTTPServer.allow_reuse_address, os.name != "nt")
        self.assertEqual(CloudAgentGatewayServer.allow_reuse_address, os.name != "nt")

        fake_sock = _FakeWinSocket()
        fake_opt = 0xFFFFFFFB
        with mock.patch.object(socket, "SO_EXCLUSIVEADDRUSE", fake_opt, create=True):
            server_mod._configure_exclusive_bind(fake_sock, platform_name="nt")
        self.assertEqual(fake_sock.calls, [(socket.SOL_SOCKET, fake_opt, 1)])

        posix_sock = _FakeWinSocket()
        with mock.patch.object(socket, "SO_EXCLUSIVEADDRUSE", fake_opt, create=True):
            server_mod._configure_exclusive_bind(posix_sock, platform_name="posix")
        self.assertEqual(posix_sock.calls, [])

    def test_port_unavailable_error_classifier_covers_errno_and_winerror(self):
        for code in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
            self.assertTrue(server_mod._is_port_unavailable_error(OSError(code, "busy")))

        win_10013 = PermissionError(13, "WinError 10013 access forbidden")
        win_10013.winerror = 10013
        self.assertTrue(server_mod._is_port_unavailable_error(win_10013))

        win_10048 = OSError(0, "WinError 10048 address in use")
        win_10048.winerror = 10048
        self.assertTrue(server_mod._is_port_unavailable_error(win_10048))

        unrelated = FileNotFoundError(errno.ENOENT, "missing file")
        self.assertFalse(server_mod._is_port_unavailable_error(unrelated))

    def test_duplicate_loopback_bind_rejected_without_disrupting_first_instance(self):
        first = self._start_local_server(port=0)
        bound_port = first.server_address[1]

        # Direct second server instantiation on the same port must fail.
        with self.assertRaises(OSError) as ctx:
            second = MemoryHTTPServer(self.db_path, port=bound_port)
            second.server_close()
        self.assertTrue(server_mod._is_port_unavailable_error(ctx.exception))

        # server.main() on the same port must exit cleanly with code 2 and friendly message.
        err_buf = io.StringIO()
        with mock.patch("sys.stderr", err_buf):
            with self.assertRaises(SystemExit) as exit_cm:
                server_mod.main(
                    ["--data", str(self.db_path), "--port", str(bound_port), "--no-browser"]
                )
        self.assertEqual(exit_cm.exception.code, 2)
        self.assertIn(str(bound_port), err_buf.getvalue())
        self.assertIn("--port", err_buf.getvalue())

        # First instance must still serve /owner/state normally.
        status, _, state = _http_json(
            "127.0.0.1", bound_port, "GET", "/owner/state", {"X-Owner-Token": first.owner_token}
        )
        self.assertEqual(status, 200)
        self.assertIn("runtime", state)

    def test_server_and_gateway_main_handle_winerror_10013_friendly_exit(self):
        win_10013 = PermissionError(13, "socket forbidden")
        win_10013.winerror = 10013

        err_local = io.StringIO()
        with mock.patch.object(server_mod, "MemoryHTTPServer", side_effect=win_10013):
            with mock.patch("sys.stderr", err_local):
                with self.assertRaises(SystemExit) as local_cm:
                    server_mod.main(["--data", str(self.db_path), "--port", "8765", "--no-browser"])
        self.assertEqual(local_cm.exception.code, 2)
        self.assertIn("8765", err_local.getvalue())
        self.assertIn("10013", err_local.getvalue())

        err_gw = io.StringIO()
        with mock.patch.object(gateway_mod, "CloudAgentGatewayServer", side_effect=win_10013):
            with mock.patch("sys.stderr", err_gw):
                with self.assertRaises(SystemExit) as gw_cm:
                    gateway_mod.main(["--data", str(self.db_path), "--port", "8766"])
        self.assertEqual(gw_cm.exception.code, 2)
        self.assertIn("8766", err_gw.getvalue())
        self.assertIn("10013", err_gw.getvalue())

    # ------------------------------------------------------------------
    # Fix 2 (P1): Local & Gateway /mcp HTTP response header injection
    # ------------------------------------------------------------------
    def test_mcp_http_header_injection_blocked_on_both_local_and_gateway(self):
        local_srv = self._start_local_server()
        gw_srv = self._start_gateway()
        local_agent, cloud_agent = self._create_cloud_and_local_agents(local_srv)

        targets = [
            ("local", local_srv.server_address[1], local_agent["token"]),
            ("gateway", gw_srv.server_address[1], cloud_agent["token"]),
        ]
        for label, port, tok in targets:
            with self.subTest(target=label):
                auth_headers = {
                    "Authorization": f"Bearer {tok}",
                    "Content-Type": "application/json",
                }
                # 1. CRLF injection in method
                body = json.dumps(
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/list\r\nX-Injected: pwned"}
                ).encode("utf-8")
                raw_hdrs, resp_body = _raw_http_post("127.0.0.1", port, "/mcp", auth_headers, body)
                self.assertIn(" 400 ", raw_hdrs.splitlines()[0])
                self.assertNotIn("X-Injected", raw_hdrs)
                self.assertNotIn("Mcp-Method:", raw_hdrs)
                self.assertEqual(json.loads(resp_body)["error"]["code"], -32600)

                # 2. Unknown method (no CRLF) must NOT be reflected in Mcp-Method
                body = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "evil/unlisted_method"}).encode("utf-8")
                raw_hdrs, resp_body = _raw_http_post("127.0.0.1", port, "/mcp", auth_headers, body)
                self.assertNotIn("Mcp-Method:", raw_hdrs)
                self.assertNotIn("evil/unlisted_method", raw_hdrs)
                self.assertEqual(json.loads(resp_body)["error"]["code"], -32601)

                # 3. CRLF / control-char injection in params.name
                body = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "memory_brief\r\nSet-Cookie: evil=1", "arguments": {}},
                    }
                ).encode("utf-8")
                raw_hdrs, resp_body = _raw_http_post("127.0.0.1", port, "/mcp", auth_headers, body)
                self.assertNotIn("Set-Cookie", raw_hdrs)
                self.assertNotIn("Mcp-Name:", raw_hdrs)
                self.assertIn("Mcp-Method: tools/call", raw_hdrs)
                self.assertEqual(json.loads(resp_body)["error"]["code"], -32602)

                # 4. Unknown tool name (no CRLF) must NOT be reflected in Mcp-Name
                body = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {"name": "nonexistent_tool", "arguments": {}},
                    }
                ).encode("utf-8")
                raw_hdrs, resp_body = _raw_http_post("127.0.0.1", port, "/mcp", auth_headers, body)
                self.assertNotIn("Mcp-Name:", raw_hdrs)
                self.assertNotIn("nonexistent_tool", raw_hdrs)
                self.assertEqual(json.loads(resp_body)["error"]["code"], -32602)

                # 5. Legitimate allowlisted method & tool emit clean Mcp-Method and Mcp-Name
                body = json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {"name": "memory_brief", "arguments": {}},
                    }
                ).encode("utf-8")
                raw_hdrs, resp_body = _raw_http_post("127.0.0.1", port, "/mcp", auth_headers, body)
                self.assertIn(" 200 ", raw_hdrs.splitlines()[0])
                self.assertIn("Mcp-Method: tools/call", raw_hdrs)
                self.assertIn("Mcp-Name: memory_brief", raw_hdrs)
                self.assertFalse(json.loads(resp_body)["result"]["isError"])

    def test_defense_in_depth_header_validator_and_gateway_resource_url(self):
        for validator in (server_mod._safe_header_pair, gateway_mod._safe_header_pair):
            self.assertTrue(validator("Mcp-Method", "tools/call"))
            self.assertFalse(validator("Mcp-Method", "tools/call\r\nX-Evil: 1"))
            self.assertFalse(validator("Mcp-Method", "bad\x00value"))
            self.assertFalse(validator("Bad Header", "ok"))
            self.assertFalse(validator("X-Test", "非ASCII值"))

        with self.assertRaises(ValueError):
            CloudAgentGatewayServer(
                self.db_path,
                host="127.0.0.1",
                port=0,
                resource_url="https://example.test\r\nX-Injected: 1",
            )
        with self.assertRaises(ValueError):
            CloudAgentGatewayServer(
                self.db_path,
                host="127.0.0.1",
                port=0,
                resource_url='https://example.test/"injected"',
            )

    # ------------------------------------------------------------------
    # Fix 3 (P2): Source-mode Connect Wizard & cwd-independent MCP entry
    # ------------------------------------------------------------------
    def test_owner_state_exposes_runtime_without_leaking_db_path_or_secrets(self):
        srv = self._start_local_server()
        port = srv.server_address[1]
        agent = srv.store.create_agent("向导校验助手", trust_zone="local_stdio")

        status, _, state = _http_json(
            "127.0.0.1", port, "GET", "/owner/state", {"X-Owner-Token": srv.owner_token}
        )
        self.assertEqual(status, 200)
        rt = state["runtime"]
        self.assertIn(rt["install_mode"], ("source", "installed"))
        self.assertTrue(Path(rt["python_executable"]).name)
        self.assertEqual(Path(rt["mcp_entry_script"]).resolve(), (REPO_ROOT / "public_memory" / "mcp.py").resolve())
        self.assertEqual(Path(rt["source_root"]).resolve(), REPO_ROOT.resolve())
        self.assertNotIn("db_path", rt)

        serialized = json.dumps(state, ensure_ascii=False)
        self.assertNotIn(str(self.db_path), serialized)
        self.assertNotIn(srv.owner_token, serialized)
        self.assertNotIn(agent["token"], serialized)

        # Unauthenticated /owner/state must fail closed (403) and public "/" must not disclose runtime paths
        status_unauth, _, body_unauth = _http_json("127.0.0.1", port, "GET", "/owner/state", {})
        self.assertEqual(status_unauth, 403)
        self.assertNotIn("source_root", json.dumps(body_unauth))

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", "/")
            resp = conn.getresponse()
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertNotIn(str(REPO_ROOT), html)
        finally:
            conn.close()

    def test_mcp_entry_scripts_run_from_unrelated_cwd_without_pythonpath(self):
        srv = self._start_local_server()
        rec = srv.store.create("林溪修补古籍", "虚构测试原文：九月整理宋版书页。")
        agent = srv.store.create_agent("异目录助手", trust_zone="local_stdio")
        srv.store.grant(
            agent["id"],
            rec["id"],
            "虚构简报标记：正在修补宋版书页。",
            brief_slot="active",
        )

        with tempfile.TemporaryDirectory(prefix="recallleaf-unrelated-cwd-") as empty_cwd:
            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k not in ("PYTHONPATH", "RECALLLEAF_API_URL", "RECALLLEAF_AGENT_TOKEN", "MNEMOSYNE_API_URL", "MNEMOSYNE_AGENT_TOKEN")
            }
            clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
            clean_env["RECALLLEAF_API_URL"] = srv.base_url
            clean_env["RECALLLEAF_AGENT_TOKEN"] = agent["token"]

            for rel_script in ("public_memory/mcp.py", "recallleaf/mcp.py"):
                script_abs = str((REPO_ROOT / rel_script).resolve())
                with self.subTest(entry=rel_script):
                    # --help succeeds without env
                    help_proc = subprocess.run(
                        [sys.executable, "-B", script_abs, "--help"],
                        cwd=empty_cwd,
                        env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"},
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=15,
                    )
                    self.assertEqual(help_proc.returncode, 0, help_proc.stderr)
                    self.assertIn("RecallLeaf", help_proc.stdout)

                    # --check succeeds with loopback env and never prints token
                    chk_proc = subprocess.run(
                        [sys.executable, "-B", script_abs, "--check"],
                        cwd=empty_cwd,
                        env=clean_env,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=15,
                    )
                    self.assertEqual(chk_proc.returncode, 0, chk_proc.stderr)
                    self.assertNotIn(agent["token"], chk_proc.stdout + chk_proc.stderr)

                    # Real stdio MCP JSON-RPC session from unrelated cwd with zero PYTHONPATH
                    requests_payload = "\n".join(
                        [
                            json.dumps(
                                {
                                    "jsonrpc": "2.0",
                                    "id": 1,
                                    "method": "initialize",
                                    "params": {"protocolVersion": "2025-11-25"},
                                }
                            ),
                            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                            json.dumps(
                                {
                                    "jsonrpc": "2.0",
                                    "id": 3,
                                    "method": "tools/call",
                                    "params": {"name": "memory_brief", "arguments": {}},
                                }
                            ),
                        ]
                    ) + "\n"
                    mcp_proc = subprocess.run(
                        [sys.executable, "-B", script_abs],
                        input=requests_payload,
                        cwd=empty_cwd,
                        env=clean_env,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=15,
                    )
                    self.assertEqual(mcp_proc.returncode, 0, mcp_proc.stderr)
                    responses = [json.loads(line) for line in mcp_proc.stdout.splitlines() if line.strip()]
                    self.assertEqual(len(responses), 3)
                    self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "recallleaf-public-memory")
                    self.assertEqual(responses[0]["result"]["serverInfo"]["version"], "0.6.1")
                    self.assertEqual(len(responses[1]["result"]["tools"]), 8)
                    brief_text = responses[2]["result"]["content"][0]["text"]
                    self.assertIn("正在修补宋版书页", brief_text)
                    self.assertNotIn(agent["token"], mcp_proc.stdout + mcp_proc.stderr)

    def test_connect_wizard_ui_and_adapter_docs_have_source_mode_and_no_stale_links(self):
        html = (REPO_ROOT / "public_memory" / "ui" / "index.html").read_text("utf-8")
        js = (REPO_ROOT / "public_memory" / "ui" / "app.js").read_text("utf-8")
        self.assertIn('id="connectMode"', html)
        self.assertIn("$('connectMode').addEventListener('change',updateConnectSnippet)", js)
        self.assertIn("cwd = ", js)
        self.assertIn("public_memory/mcp.py", js)
        self.assertIn("idempotency_conflict", js)

        for rel in (
            "adapters/codex/README.md",
            "adapters/workbuddy/README.md",
            "adapters/workbuddy/mcp.json.example",
        ):
            content = (REPO_ROOT / rel).read_text("utf-8")
            self.assertNotIn("mnemosyne-memory", content, rel)
        wb_cfg = json.loads((REPO_ROOT / "adapters" / "workbuddy" / "mcp.json.example").read_text("utf-8"))
        wb_args = wb_cfg["mcpServers"]["recallleaf_memory"]["args"]
        self.assertTrue(any("public_memory/mcp.py" in a for a in wb_args))
        self.assertEqual(
            wb_cfg["mcpServers"]["recallleaf_memory"]["env"]["RECALLLEAF_AGENT_TOKEN"],
            "${RECALLLEAF_AGENT_TOKEN}",
        )

    # ------------------------------------------------------------------
    # Fix 4 (P2): Strict idempotency payload-conflict detection
    # ------------------------------------------------------------------
    def test_import_idempotency_replay_vs_conflict_across_rest_gateway_and_mcp(self):
        local_srv = self._start_local_server()
        gw_srv = self._start_gateway()
        local_agent, cloud_agent = self._create_cloud_and_local_agents(local_srv)

        payload_v1 = {
            "filename": "notes-a.txt",
            "mode": "text",
            "data_b64": base64.b64encode("第一版虚构内容：林溪整理旧书签。".encode("utf-8")).decode("ascii"),
            "idempotency_key": "idem-import-001",
        }
        payload_v2_diff = {
            "filename": "notes-a.txt",
            "mode": "text",
            "data_b64": base64.b64encode("第二版完全不同的虚构正文：绝不能被静默忽略。".encode("utf-8")).decode("ascii"),
            "idempotency_key": "idem-import-001",
        }

        # 1. First import succeeds (200, {"imported": 1})
        st, _, res1 = _http_json(
            "127.0.0.1",
            local_srv.server_address[1],
            "POST",
            "/v1/memory/import",
            {"Authorization": f"Bearer {local_agent['token']}"},
            payload_v1,
        )
        self.assertEqual((st, res1), (200, {"imported": 1}))

        # 2. Exact same key + exact same payload replays safely (200) without duplicating
        st, _, res2 = _http_json(
            "127.0.0.1",
            local_srv.server_address[1],
            "POST",
            "/v1/memory/import",
            {"Authorization": f"Bearer {local_agent['token']}"},
            payload_v1,
        )
        self.assertEqual((st, res2), (200, {"imported": 1}))

        # 3. Same key + DIFFERENT payload on local REST returns 409 Conflict
        st, _, res3 = _http_json(
            "127.0.0.1",
            local_srv.server_address[1],
            "POST",
            "/v1/memory/import",
            {"Authorization": f"Bearer {local_agent['token']}"},
            payload_v2_diff,
        )
        self.assertEqual(st, 409)
        self.assertIn("conflict", res3.get("error", "").lower())

        # Original record intact, no second record added, audit logged idempotency_conflict
        records = local_srv.store.list_records()
        self.assertEqual(len(records), 1)
        self.assertIn("第一版虚构内容", records[0]["body"])
        self.assertNotIn("第二版完全不同", records[0]["body"])
        st_audit, _, owner_state = _http_json(
            "127.0.0.1",
            local_srv.server_address[1],
            "GET",
            "/owner/state",
            {"X-Owner-Token": local_srv.owner_token},
        )
        self.assertEqual(st_audit, 200)
        self.assertTrue(any(a["outcome"] == "idempotency_conflict" for a in owner_state["audit"]))

        # 4. Local MCP HTTP surfaces explicit conflict error (isError=True)
        st, _, mcp_res = _http_json(
            "127.0.0.1",
            local_srv.server_address[1],
            "POST",
            "/mcp",
            {"Authorization": f"Bearer {local_agent['token']}"},
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {
                    "name": "memory_import",
                    "arguments": {
                        "mode": "text",
                        "filename": "notes-a.txt",
                        "data_b64": base64.b64encode("第三版冲突内容".encode("utf-8")).decode("ascii"),
                        "idempotency_key": "idem-import-001",
                    },
                },
            },
        )
        self.assertEqual(st, 200)
        self.assertTrue(mcp_res["result"]["isError"])
        self.assertIn("Idempotency key conflict", mcp_res["result"]["content"][0]["text"])

        # 5. Stdio MCP surfaces explicit conflict error via 409 handling
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("RECALLLEAF_API_URL", "RECALLLEAF_AGENT_TOKEN", "MNEMOSYNE_API_URL", "MNEMOSYNE_AGENT_TOKEN")
        }
        clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
        clean_env["RECALLLEAF_API_URL"] = local_srv.base_url
        clean_env["RECALLLEAF_AGENT_TOKEN"] = local_agent["token"]
        stdio_req = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {
                            "name": "memory_import",
                            "arguments": {
                                "mode": "text",
                                "filename": "notes-a.txt",
                                "data_b64": base64.b64encode("第四版冲突内容".encode("utf-8")).decode("ascii"),
                                "idempotency_key": "idem-import-001",
                            },
                        },
                    }
                ),
            ]
        ) + "\n"
        proc = subprocess.run(
            [sys.executable, "-B", str((REPO_ROOT / "public_memory" / "mcp.py").resolve())],
            input=stdio_req,
            env=clean_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stdio_out = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        self.assertTrue(stdio_out[1]["result"]["isError"])
        self.assertIn("Idempotency key conflict", stdio_out[1]["result"]["content"][0]["text"])

        # 6. Cloud gateway REST and /mcp also return 409 / conflict error
        gw_payload_1 = dict(payload_v1, idempotency_key="gw-idem-001")
        gw_payload_2 = dict(payload_v2_diff, idempotency_key="gw-idem-001")
        st, _, _ = _http_json(
            "127.0.0.1",
            gw_srv.server_address[1],
            "POST",
            "/v1/memory/import",
            {"Authorization": f"Bearer {cloud_agent['token']}"},
            gw_payload_1,
        )
        self.assertEqual(st, 200)
        st, _, gw_conflict = _http_json(
            "127.0.0.1",
            gw_srv.server_address[1],
            "POST",
            "/v1/memory/import",
            {"Authorization": f"Bearer {cloud_agent['token']}"},
            gw_payload_2,
        )
        self.assertEqual(st, 409)
        self.assertIn("conflict", gw_conflict.get("error", "").lower())

    def test_note_idempotency_conflict_and_legacy_014_schema_migration(self):
        srv = self._start_local_server()
        agent = srv.store.create_agent("手记幂等助手", trust_zone="local_stdio")
        srv.store.set_notes_permission(agent["id"], True)

        note_v1 = {
            "note_type": "reflection",
            "title": "关于整理节奏的观察",
            "body": "原版手记正文：晚间复盘更从容。",
            "tags": ["节奏"],
            "idempotency_key": "note-idem-001",
        }
        note_v2_diff = {
            "note_type": "reflection",
            "title": "关于整理节奏的观察",
            "body": "冲突手记正文：内容被替换，不能误报成功。",
            "tags": ["节奏"],
            "idempotency_key": "note-idem-001",
        }
        note_v3_diff_tags = {
            "note_type": "reflection",
            "title": "关于整理节奏的观察",
            "body": "原版手记正文：晚间复盘更从容。",
            "tags": ["另一标签"],
            "idempotency_key": "note-idem-001",
        }

        st, _, n1 = _http_json(
            "127.0.0.1",
            srv.server_address[1],
            "POST",
            "/v1/notes",
            {"Authorization": f"Bearer {agent['token']}"},
            note_v1,
        )
        self.assertEqual(st, 200)
        self.assertFalse(n1.get("deduplicated", False))

        st, _, n2 = _http_json(
            "127.0.0.1",
            srv.server_address[1],
            "POST",
            "/v1/notes",
            {"Authorization": f"Bearer {agent['token']}"},
            note_v1,
        )
        self.assertEqual(st, 200)
        self.assertTrue(n2.get("deduplicated"))
        self.assertEqual(n2["id"], n1["id"])

        for conflict_payload in (note_v2_diff, note_v3_diff_tags):
            st, _, n_err = _http_json(
                "127.0.0.1",
                srv.server_address[1],
                "POST",
                "/v1/notes",
                {"Authorization": f"Bearer {agent['token']}"},
                conflict_payload,
            )
            self.assertEqual(st, 409)
            self.assertIn("conflict", n_err.get("error", "").lower())

        # Simulate legacy 0.1.4 DB lacking payload_hash column and holding a legacy key row
        legacy_db = Path(self.tmp.name) / "legacy_014.sqlite3"
        legacy_store = MemoryStore(legacy_db)
        legacy_agent = legacy_store.create_agent("旧库助手")
        legacy_store.set_import_permission(legacy_agent["id"], True)
        legacy_store.set_notes_permission(legacy_agent["id"], True)
        with closing(sqlite3.connect(legacy_db)) as conn:
            conn.execute("ALTER TABLE import_idempotency DROP COLUMN payload_hash")
            conn.execute("ALTER TABLE note_idempotency DROP COLUMN payload_hash")
            conn.execute(
                "INSERT INTO import_idempotency(agent_id, key, batch_id, imported_count, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (legacy_agent["id"], "legacy-key-1", "batch-legacy", 1, "2026-01-01T00:00:00Z"),
            )
            conn.execute(
                "INSERT INTO note_idempotency(agent_id, key, note_id, created_at) "
                "VALUES (?, ?, ?, ?)",
                (legacy_agent["id"], "legacy-note-1", "note-legacy", "2026-01-01T00:00:00Z"),
            )
            conn.commit()

        # Re-open with 0.1.5 MemoryStore: auto-adds payload_hash and fails closed on legacy NULL hash
        upgraded = MemoryStore(legacy_db)
        with closing(sqlite3.connect(legacy_db)) as conn:
            imp_cols = {r[1] for r in conn.execute("PRAGMA table_info(import_idempotency)")}
            note_cols = {r[1] for r in conn.execute("PRAGMA table_info(note_idempotency)")}
        self.assertIn("payload_hash", imp_cols)
        self.assertIn("payload_hash", note_cols)

        with self.assertRaises(IdempotencyConflictError):
            upgraded.agent_import_records(
                legacy_agent["token"],
                prepare_import("legacy.txt", b"new content", "text"),
                idempotency_key="legacy-key-1",
            )
        with self.assertRaises(IdempotencyConflictError):
            upgraded.agent_write_note(
                legacy_agent["token"],
                "reflection",
                "旧键冲突测试",
                "不同内容",
                idempotency_key="legacy-note-1",
            )

    # ------------------------------------------------------------------
    # Fix 5 (P2): Cross-platform default_database & zero os.name mocking
    # ------------------------------------------------------------------
    def test_default_database_cross_platform_without_patching_os_name(self):
        base = Path(self.tmp.name) / "profiles"
        win_local = base / "win_local"
        posix_xdg = base / "posix_xdg"
        posix_home = base / "posix_home"
        win_local.mkdir(parents=True)
        posix_xdg.mkdir(parents=True)
        posix_home.mkdir(parents=True)

        # Windows fresh -> RecallLeaf
        p = default_database(env={"LOCALAPPDATA": str(win_local)}, home=posix_home, platform_name="nt")
        self.assertEqual(p, win_local / "RecallLeaf" / "memory.sqlite3")

        # Windows legacy fallback -> MnemosynePublic when RecallLeaf does not exist yet
        legacy_win = win_local / "MnemosynePublic" / "memory.sqlite3"
        legacy_win.parent.mkdir(parents=True)
        legacy_win.write_bytes(b"")
        p = default_database(env={"LOCALAPPDATA": str(win_local)}, home=posix_home, platform_name="nt")
        self.assertEqual(p, legacy_win)

        # POSIX XDG fresh -> RecallLeaf
        p = default_database(env={"XDG_DATA_HOME": str(posix_xdg)}, home=posix_home, platform_name="posix")
        self.assertEqual(p, posix_xdg / "RecallLeaf" / "memory.sqlite3")

        # POSIX home fallback without XDG_DATA_HOME
        p = default_database(env={}, home=posix_home, platform_name="posix")
        self.assertEqual(p, posix_home / ".local" / "share" / "RecallLeaf" / "memory.sqlite3")

        # Explicit RECALLLEAF_DATA_PATH overrides everything
        explicit = base / "custom" / "explicit.sqlite3"
        p = default_database(
            env={"RECALLLEAF_DATA_PATH": str(explicit), "LOCALAPPDATA": str(win_local)},
            home=posix_home,
            platform_name="nt",
        )
        self.assertEqual(p, explicit)

    def test_no_test_file_patches_os_name(self):
        patch_re = re.compile(r"""patch(?:\.object)?\s*\(\s*(?:["']os\.name["']|os\s*,\s*["']name["'])""")
        for test_file in sorted((REPO_ROOT / "tests").glob("test_*.py")):
            text = test_file.read_text("utf-8")
            self.assertIsNone(
                patch_re.search(text),
                f"{test_file.name} must not patch os.name (breaks pathlib on Windows)",
            )


if __name__ == "__main__":
    unittest.main()
