"""Synthetic MCP handshake/security tests and an opt-in empty-demo API probe."""
from __future__ import annotations

import asyncio
import base64
import http.client
import importlib.util
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from public_memory import mcp

TOKEN = "synthetic-agent-token-12345678"


class Backend(BaseHTTPRequestHandler):
    calls = []
    import_allowed = False
    def do_GET(self):
        type(self).calls.append((self.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization") != "Bearer " + TOKEN:
            self.send_error(401, "forbidden")
            return
        if self.path.startswith("/v1/memory/search?q="):
            if "redirect" in self.path:
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:1/owner/private")
                self.end_headers()
                return
            if "oversize" in self.path:
                data = b"x" * (mcp.MAX_RESPONSE + 1)
            elif "untrusted" in self.path:
                data = b'{"results":[{"id":"bad/route","excerpt":"no"}]}'
            else:
                data = json.dumps({"results": [{"id": "grant-1", "excerpt": "synthetic sample",
                    "owner": TOKEN, "private": "not returned"}]}).encode()
        elif self.path == "/v1/memory/item/grant-1":
            data = b'{"id":"grant-1","excerpt":"synthetic sample","owner":"not returned"}'
        elif self.path == "/v1/memory/item/echo":
            data = json.dumps({"id":"echo","excerpt":TOKEN}).encode()
        else:
            # The private backend reason must never reach protocol stdout.
            self.send_error(404, TOKEN)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(data)

    def do_POST(self):
        type(self).calls.append((self.path,self.headers.get("Authorization")))
        data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path!="/v1/memory/import" or self.headers.get("Authorization")!="Bearer "+TOKEN or not self.import_allowed:
            self.send_error(403,TOKEN)
            return
        if set(data)!={"filename","data_b64","mode"}:
            self.send_error(400)
            return
        raw=json.dumps({"imported":1,"id":"should-not-return","excerpt":TOKEN}).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


def request(n, method, params=None):
    return {"jsonrpc": "2.0", "id": n, "method": method, "params": params or {}}


def notify(method):
    return {"jsonrpc": "2.0", "method": method}


class Adapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = "http://127.0.0.1:" + str(cls.http.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        Backend.calls.clear()
        Backend.import_allowed=False
        self.api = mcp.LocalAPI(self.url, TOKEN)
        self.session = mcp.Session(self.api)

    def initialize(self, version="2024-11-05"):
        output = self.session.handle(request(1, "initialize", {"protocolVersion": version,
            "capabilities": {}, "clientInfo": {"name": "synthetic-client", "version": "1"}}))
        self.assertEqual(output["result"]["protocolVersion"], version)
        self.assertIsNone(self.session.handle(notify("notifications/initialized")))
        return output

    def call(self, name, args):
        return self.session.handle(request(2, "tools/call", {"name": name, "arguments": args}))

    def test_handshake_all_supported_versions_and_scoped_tools(self):
        for version in mcp.VERSIONS:
            self.session = mcp.Session(self.api)
            init = self.initialize(version)
            self.assertEqual(set(init["result"]["capabilities"]), {"tools"})
            tools = self.session.handle(request(2, "tools/list"))["result"]["tools"]
            self.assertEqual(
                {t["name"] for t in tools},
                {
                    "memory_brief",
                    "memory_search",
                    "memory_read",
                    "memory_import",
                    "note_list",
                    "note_read",
                    "note_write",
                    "note_edit",
                },
            )
            hints={t["name"]:t["annotations"]["readOnlyHint"] for t in tools}
            self.assertEqual(
                hints,
                {
                    "memory_brief": True,
                    "memory_search": True,
                    "memory_read": True,
                    "memory_import": False,
                    "note_list": True,
                    "note_read": True,
                    "note_write": False,
                    "note_edit": False,
                },
            )
        self.assertEqual(Backend.calls, [])
        self.session = mcp.Session(self.api)
        result = self.session.handle(request(1, "initialize", {"protocolVersion":"unknown-future"}))
        self.assertIn(result["result"]["protocolVersion"], mcp.VERSIONS)

    def test_protocol_state_notifications_and_bad_methods(self):
        self.assertEqual(self.session.handle(request(1, "tools/list"))["error"]["code"], -32002)
        self.session.handle(request(1, "initialize", {"protocolVersion":"2024-11-05"}))
        self.assertEqual(self.session.handle(request(2, "tools/list"))["error"]["code"], -32002)
        self.assertIsNone(self.session.handle(notify("notifications/initialized")))
        for method in ("resources/list", "resources/read", "prompts/list", "owner/list", "tools/write"):
            self.assertEqual(self.session.handle(request(3, method))["error"]["code"], -32601)
        self.assertIsNone(self.session.handle(notify("tools/call")))
        self.assertEqual(Backend.calls, [])

    def test_search_read_whitelist_and_token(self):
        self.initialize()
        got = self.call("memory_search", {"query":"星星&scope=all", "limit":1})["result"]
        self.assertEqual(json.loads(got["content"][0]["text"]), {"results":[{"id":"grant-1","excerpt":"synthetic sample"}]})
        self.assertFalse(got["isError"])
        got = self.call("memory_read", {"id":"grant-1"})["result"]
        self.assertEqual(json.loads(got["content"][0]["text"]), {"id":"grant-1","excerpt":"synthetic sample"})
        self.assertEqual(len(Backend.calls), 2)
        self.assertIn("%26scope%3Dall", Backend.calls[0][0])
        self.assertTrue(all(auth == "Bearer "+TOKEN for _,auth in Backend.calls))
        self.assertNotIn(TOKEN, json.dumps(got))
        echo = self.call("memory_read", {"id":"echo"})["result"]
        self.assertNotIn(TOKEN,json.dumps(echo))

    def test_fail_closed_and_uniform_errors(self):
        self.initialize()
        missing = self.call("memory_read", {"id":"private-other"})["result"]
        revoked = self.call("memory_read", {"id":"revoked"})["result"]
        self.assertEqual(missing, revoked)
        self.assertTrue(missing["isError"])
        self.assertNotIn(TOKEN,json.dumps(missing))
        for key in ("../owner", "%2Fowner", "abc?file=x", "https://example.org"):
            self.assertTrue(self.call("memory_read", {"id":key})["result"]["isError"])
        self.assertEqual(len(Backend.calls), 2)
        self.assertTrue(self.call("memory_search", {"query":"x","limit":True})["result"]["isError"])
        self.assertTrue(self.call("memory_search", {"query":"x","owner":True})["result"]["isError"])
        self.assertEqual(len(Backend.calls), 2)
        for q in ("redirect","untrusted","oversize"):
            got=self.call("memory_search",{"query":q})["result"]
            self.assertTrue(got["isError"])
        self.assertEqual(len(Backend.calls), 5)

    def test_import_scope_fields_and_size_bound(self):
        self.initialize()
        args={"filename":"unknown.format","data_b64":base64.b64encode(b"opaque").decode(),"mode":"original"}
        denied=self.call("memory_import",args)["result"]
        self.assertTrue(denied["isError"])
        self.assertNotIn(TOKEN,json.dumps(denied))
        self.assertEqual(Backend.calls,[("/v1/memory/import","Bearer "+TOKEN)])
        Backend.import_allowed=True
        for mode in ("original","text","records"):
            result=self.call("memory_import",{**args,"mode":mode})["result"]
            self.assertFalse(result["isError"])
            self.assertEqual(json.loads(result["content"][0]["text"]),{"imported":1})
        for bad in ({**args,"filename":"../escape"},{**args,"mode":"auto"},{**args,"data_b64":"AB!!"},
                    {**args,"data_b64":base64.b64encode(b"A"*(mcp.MAX_IMPORT_BYTES+1)).decode()},
                    {**args,"owner":True}):
            self.assertTrue(self.call("memory_import",bad)["result"]["isError"])
        self.assertEqual(len(Backend.calls),4)
        # Full-size import fits the bounded NDJSON framing; no filesystem reads
        # and no format detection even for an unknown extension.
        args["data_b64"]=base64.b64encode(b"x"*mcp.MAX_IMPORT_BYTES).decode()
        messages=[request(1,"initialize",{"protocolVersion":"2024-11-05"}),notify("notifications/initialized"),
                  request(2,"tools/call",{"name":"memory_import","arguments":args})]
        sink=io.BytesIO()
        mcp.serve(io.BytesIO(b"\n".join(json.dumps(x).encode() for x in messages)+b"\n"),sink,self.api)
        rows=[json.loads(line) for line in sink.getvalue().splitlines()]
        self.assertEqual(json.loads(rows[-1]["result"]["content"][0]["text"]),{"imported":1})

    def test_loopback_only_config(self):
        for url in ("https://127.0.0.1:8765", "http://example.org:8765", "http://127.0.0.2:8765",
                    "http://127.0.0.1:8765/owner", "http://127.0.0.1:8765?q=x",
                    "http://127.0.0.1:8765#fragment", "http://u@localhost:8765",
                    "http://localhost", "http://2130706433:8765", "http://127.0.0.1:0"):
            with self.assertRaises(mcp.AdapterError):
                mcp.LocalAPI(url,TOKEN)
        for bad in ("", "abc\r\nX-Injected: yes"):
            with self.assertRaises(mcp.AdapterError):
                mcp.LocalAPI(self.url,bad)
        self.assertEqual(mcp.LocalAPI(f"http://localhost:{self.http.server_port}",TOKEN).host,"127.0.0.1")

    def test_stdio_child_real_framing(self):
        messages = [request(1,"initialize",{"protocolVersion":"2024-11-05"}),notify("notifications/initialized"),
                    request(2,"tools/list"),request(3,"tools/call",{"name":"memory_read","arguments":{"id":"grant-1"}})]
        payload = b"\n".join(json.dumps(x).encode() for x in messages)+b"\n"
        env=dict(os.environ,MNEMOSYNE_AGENT_TOKEN=TOKEN,MNEMOSYNE_API_URL=self.url,
                 HTTP_PROXY="http://127.0.0.1:1",HTTPS_PROXY="http://127.0.0.1:1")
        proc=subprocess.run([sys.executable,"-m","public_memory.mcp"],input=payload,capture_output=True,
                            cwd=Path(__file__).resolve().parents[1],env=env,timeout=15)
        self.assertEqual(proc.returncode,0)
        self.assertEqual(proc.stderr,b"")
        rows=[json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r["id"] for r in rows],[1,2,3])
        self.assertFalse(rows[-1]["result"]["isError"])
        self.assertNotIn(TOKEN.encode(),proc.stdout)

    def test_malformed_and_bounded_stdio(self):
        source=io.BytesIO(b"not json\n"+b"x"*(mcp.MAX_FRAME+10)+b"\n"+json.dumps(request(9,"ping")).encode()+b"\n")
        sink=io.BytesIO()
        mcp.serve(source,sink,self.api)
        rows=[json.loads(line) for line in sink.getvalue().splitlines()]
        self.assertEqual([row.get("error",{}).get("code") for row in rows],[-32700,-32700,None])
        self.assertEqual(rows[-1]["id"],9)


class RealAPI(unittest.TestCase):
    def setUp(self):
        from public_memory.server import MemoryHTTPServer
        self.temp=tempfile.TemporaryDirectory(prefix="mnemo-public-mcp-")
        self.addCleanup(self.temp.cleanup)
        self.http=MemoryHTTPServer(Path(self.temp.name)/"synthetic.sqlite",0)
        self.addCleanup(self.http.server_close)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.http.shutdown)
        store=self.http.store
        a=store.create_agent("synthetic-A")
        b=store.create_agent("synthetic-B")
        item=store.create("private title","hidden-original-only")
        self.other_token=b["token"]
        self.record_id=item["id"]
        self.agent=a
        self.grant=store.grant(a["id"],item["id"],"synthetic share only")
        self.forbidden=store.grant(b["id"],item["id"],"other agent only")
        self.url=self.http.base_url

    def permission(self,allowed):
        connection=http.client.HTTPConnection("127.0.0.1",self.http.server_port,timeout=5)
        try:
            connection.request("POST","/owner/agents/import-permission",
                body=json.dumps({"id":self.agent["id"],"allowed":allowed}),
                headers={"Content-Type":"application/json","X-Owner-Token":self.http.owner_token})
            response=connection.getresponse()
            response.read()
            self.assertEqual(response.status,200)
        finally:
            connection.close()

    def test_real_api_import_permission_is_separate_from_read(self):
        session=mcp.Session(mcp.LocalAPI(self.url,self.agent["token"]))
        session.handle(request(1,"initialize",{"protocolVersion":"2024-11-05"}))
        session.handle(notify("notifications/initialized"))
        def call(name,args):
            return session.handle(request(3,"tools/call",{"name":name,"arguments":args}))["result"]
        cases=[("original","unknown.format",b"X"*mcp.MAX_IMPORT_BYTES),
               ("text","source.txt",b"synthetic imported-only keyword"),
               ("records","bundle.json",json.dumps({"schema_version":1,"records":[{"title":"synthetic record","body":"imported-only keyword"}]}).encode())]
        args=lambda mode,name,data:{"filename":name,"mode":mode,"data_b64":base64.b64encode(data).decode()}
        before=len(self.http.store.list_records())
        self.assertTrue(call("memory_import",args(*cases[0]))["isError"])
        self.assertEqual(len(self.http.store.list_records()),before)
        self.permission(True)
        for case in cases:
            response=call("memory_import",args(*case))
            self.assertFalse(response["isError"])
            self.assertEqual(json.loads(response["content"][0]["text"]),{"imported":1})
        self.assertEqual(len(self.http.store.list_records()),before+3)
        search=call("memory_search",{"query":"imported-only"})
        self.assertFalse(search["isError"])
        self.assertEqual(json.loads(search["content"][0]["text"]),{"results":[]})
        self.permission(False)
        self.assertTrue(call("memory_import",args(*cases[1]))["isError"])
        self.assertEqual(len(self.http.store.list_records()),before+3)

    def test_real_api_search_read_revoke_and_cross_agent(self):
        session=mcp.Session(mcp.LocalAPI(self.url,self.agent["token"]))
        session.handle(request(1,"initialize",{"protocolVersion":"2024-11-05"}))
        session.handle(notify("notifications/initialized"))
        def call(name,args):
            return session.handle(request(3,"tools/call",{"name":name,"arguments":args}))["result"]
        search=call("memory_search",{"query":"synthetic"})
        self.assertFalse(search["isError"])
        self.assertEqual(json.loads(search["content"][0]["text"])["results"],[{"id":self.grant,"excerpt":"synthetic share only"}])
        self.assertEqual(json.loads(call("memory_search",{"query":"hidden-original-only"})["content"][0]["text"]),{"results":[]})
        allowed=call("memory_read",{"id":self.grant})
        self.assertFalse(allowed["isError"])
        denied=call("memory_read",{"id":self.forbidden})
        self.assertTrue(denied["isError"])
        self.assertEqual(denied,call("memory_read",{"id":self.record_id}))
        self.http.store.revoke(self.agent["id"],self.record_id)
        self.assertEqual(denied,call("memory_read",{"id":self.grant}))

    @staticmethod
    def _sdk_protocol_version(init_obj):
        return getattr(init_obj, "protocol_version", getattr(init_obj, "protocolVersion", None))

    @staticmethod
    def _sdk_is_error(result_obj):
        if hasattr(result_obj, "is_error"):
            return bool(result_obj.is_error)
        return bool(getattr(result_obj, "isError", False))

    def test_sdk_field_compat_helpers_cover_v1_and_v2(self):
        class _V1Init:
            protocolVersion = "2025-03-26"

        class _V2Init:
            protocol_version = "2025-03-26"

        class _V1Result:
            isError = True

        class _V2Result:
            is_error = True

        class _V2OkResult:
            is_error = False

        self.assertEqual(self._sdk_protocol_version(_V1Init()), "2025-03-26")
        self.assertEqual(self._sdk_protocol_version(_V2Init()), "2025-03-26")
        self.assertTrue(self._sdk_is_error(_V1Result()))
        self.assertTrue(self._sdk_is_error(_V2Result()))
        self.assertFalse(self._sdk_is_error(_V2OkResult()))

    @unittest.skipUnless(importlib.util.find_spec("mcp"),"optional official MCP Python SDK not installed")
    def test_official_sdk_over_real_backend(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def verify():
            server=StdioServerParameters(command=sys.executable,args=["-m","public_memory.mcp"],
                cwd=str(Path(__file__).resolve().parents[1]),env={
                    "MNEMOSYNE_AGENT_TOKEN":self.agent["token"],"MNEMOSYNE_API_URL":self.url})
            async with stdio_client(server) as (reader,writer):
                async with ClientSession(reader,writer) as session:
                    init=await session.initialize()
                    self.assertIn(self._sdk_protocol_version(init),mcp.VERSIONS)
                    listed=await session.list_tools()
                    self.assertEqual(
                        {t.name for t in listed.tools},
                        {
                            "memory_brief",
                            "memory_search",
                            "memory_read",
                            "memory_import",
                            "note_list",
                            "note_read",
                            "note_write",
                            "note_edit",
                        },
                    )
                    found=await session.call_tool("memory_search",{"query":"synthetic"})
                    self.assertFalse(self._sdk_is_error(found))
                    self.assertEqual(json.loads(found.content[0].text)["results"][0]["id"],self.grant)
                    read=await session.call_tool("memory_read",{"id":self.grant})
                    self.assertFalse(self._sdk_is_error(read))
                    missing=await session.call_tool("memory_read",{"id":self.forbidden})
                    self.assertTrue(self._sdk_is_error(missing))
                    self.http.store.revoke(self.agent["id"],self.record_id)
                    revoked=await session.call_tool("memory_read",{"id":self.grant})
                    self.assertTrue(self._sdk_is_error(revoked))
                    payload={"filename":"sdk.txt","data_b64":base64.b64encode(b"sdk imported-only").decode(),"mode":"text"}
                    denied=await session.call_tool("memory_import",payload)
                    self.assertTrue(self._sdk_is_error(denied))
                    self.permission(True)
                    imported=await session.call_tool("memory_import",payload)
                    self.assertFalse(self._sdk_is_error(imported))
                    self.assertEqual(json.loads(imported.content[0].text),{"imported":1})
                    search=await session.call_tool("memory_search",{"query":"imported-only"})
                    self.assertFalse(self._sdk_is_error(search))
                    self.assertEqual(json.loads(search.content[0].text),{"results":[]})
                    self.permission(False)
                    self.assertTrue(self._sdk_is_error(await session.call_tool("memory_import",payload)))
        asyncio.run(verify())


def demo_probe():
    """Opt-in smoke check against a server the caller explicitly started with synthetic data.

    Only reports handshake/search/read/unknown-read status, not IDs or excerpts.
    No owner credentials, production profiles or writes.
    """
    if os.environ.get("MNEMOSYNE_SYNTHETIC_MCP_PROBE") != "1":
        raise SystemExit("Refusing: set MNEMOSYNE_SYNTHETIC_MCP_PROBE=1 only for a disposable demo API.")
    api=mcp.LocalAPI.from_env()
    session=mcp.Session(api)
    init=session.handle(request(1,"initialize",{"protocolVersion":"2024-11-05"}))
    assert init["result"]["protocolVersion"] == "2024-11-05"
    session.handle(notify("notifications/initialized"))
    assert len(session.handle(request(2,"tools/list"))["result"]["tools"]) == 8
    got=session.handle(request(3,"tools/call",{"name":"memory_search","arguments":{"query":"synthetic","limit":5}}))["result"]
    assert not got["isError"]
    hits=json.loads(got["content"][0]["text"])["results"]
    if hits:
        read=session.handle(request(4,"tools/call",{"name":"memory_read","arguments":{"id":hits[0]["id"]}}))["result"]
        assert not read["isError"]
    denied=session.handle(request(5,"tools/call",{"name":"memory_read","arguments":{"id":"missing-grant-probe-20261230"}}))["result"]
    assert denied["isError"]
    print("Synthetic real-API adapter probe PASS: search, granted read when a sample exists, missing grant denied.")


if __name__=="__main__":
    if sys.argv[1:]==["--demo-probe"]:
        demo_probe()
    else:
        unittest.main()
