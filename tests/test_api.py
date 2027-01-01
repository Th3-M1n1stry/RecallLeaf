import base64
import http.client
import json
import sqlite3
import os
import subprocess
import sys
from contextlib import closing
from pathlib import Path
import tempfile
from threading import Thread
import unittest

from public_memory.server import MemoryHTTPServer


class LocalAPITest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.server = MemoryHTTPServer(self.path)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.owner = {"X-Owner-Token": self.server.owner_token}

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(4)
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, body=None, headers=None):
        all_headers = dict(headers or {})
        if body is not None:
            all_headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode("utf-8")
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=4)
        try:
            conn.request(method, path, body, all_headers)
            response = conn.getresponse()
            raw = response.read()
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            if response.getheader("Content-Type", "").startswith("application/json"):
                return response.status, json.loads(raw)
            return response.status, raw
        finally:
            conn.close()

    def action(self, path, **body):
        status, data = self.request("POST", "/owner/" + path, body, self.owner)
        self.assertEqual(status, 200, data)
        return data

    def test_existing_non_template_database_refused_and_unchanged(self):
        unrelated = Path(self.tmp.name) / "unrelated.sqlite3"
        with closing(sqlite3.connect(unrelated)) as db, db:
            db.execute("CREATE TABLE unrelated (body TEXT)")
            db.execute("INSERT INTO unrelated VALUES ('fictional sample')")
        before = unrelated.read_bytes()
        with self.assertRaises(ValueError):
            MemoryHTTPServer(unrelated)
        self.assertEqual(before, unrelated.read_bytes())

    def test_blank_and_owner_auth(self):
        status, state = self.request("GET", "/owner/state", headers=self.owner)
        self.assertEqual(status, 200)
        self.assertEqual(state["records"], [])
        self.assertEqual(state["agents"], [])
        self.assertEqual(state["grants"], [])
        self.assertEqual(self.request("GET", "/owner/state")[0], 403)
        self.assertEqual(self.request("POST", "/owner/records", {"title": "Fictional", "body": "Never written"})[0], 403)
        self.assertEqual(self.request("GET", "/v1/memory/search", headers=self.owner)[0], 403)

    def test_scopes_and_revocation(self):
        r = self.action("records", title="A fictional mountain", body="private-fictitious-body", tags=["example"])
        other = self.action("records", title="Hidden fictional record", body="unshared example")
        a = self.action("agents", name="Sample agent one")
        b = self.action("agents", name="Sample agent two")
        auth = {"Authorization": "Bearer " + a["token"]}
        auth_b = {"Authorization": "Bearer " + b["token"]}
        self.assertEqual(self.request("GET", "/owner/state", headers=auth)[0], 403)
        self.assertEqual(self.request("GET", "/v1/memory/search", headers=auth), (200, {"results": []}))
        g = self.action("grants", record_id=r["id"], agent_id=a["id"], excerpt="sample shared text", version=r["version"])
        self.assertEqual(self.request("GET", "/v1/memory/search?q=sample", headers=auth), (200, {"results": [{"id": g["id"], "excerpt": "sample shared text"}]}))
        self.assertEqual(self.request("GET", "/v1/memory/search?q=private", headers=auth), (200, {"results": []}))
        self.assertEqual(self.request("GET", "/v1/memory/search", headers=auth_b), (200, {"results": []}))
        self.assertEqual(self.request("GET", "/v1/memory/item/" + g["id"], headers=auth), (200, {"id": g["id"], "excerpt": "sample shared text"}))
        self.assertEqual(self.request("GET", "/v1/memory/item/" + g["id"], headers=auth_b), self.request("GET", "/v1/memory/item/nonexistent", headers=auth_b))
        self.assertEqual(self.request("GET", "/v1/memory/item/" + other["id"], headers=auth_b)[0], 404)
        self.assertEqual(self.request("GET", "/owner/state", headers=self.owner)[0], 200)
        result = self.request("POST", "/owner/records/update", {"id": r["id"], "title": "Revised", "body": "New text", "tags": [], "version": r["version"]}, self.owner)
        self.assertEqual(result[0], 200)
        self.assertEqual(self.request("GET", "/v1/memory/item/" + g["id"], headers=auth)[0], 404)
        self.action("agents/revoke", id=a["id"])
        self.assertEqual(self.request("GET", "/v1/memory/search", headers=auth)[0], 403)
        self.action("records/delete", id=other["id"])

    def test_revocation_stale_version_and_no_token_in_owner_state(self):
        r = self.action("records", title="Fictional", body="Body")
        a = self.action("agents", name="Sample")
        auth = {"Authorization": "Bearer " + a["token"]}
        stale = r["version"]
        r = self.action("records/update", id=r["id"], title="Revised", body="New", version=stale)
        withheld = self.request("POST", "/owner/grants", {"agent_id": a["id"], "record_id": r["id"], "excerpt": "Stale", "version": stale}, self.owner)
        self.assertNotEqual(withheld[0], 200)
        state = self.request("GET", "/owner/state", headers=self.owner)[1]
        self.assertNotIn(a["token"], json.dumps(state))
        g = self.action("grants", agent_id=a["id"], record_id=r["id"], excerpt="Okay", version=r["version"])
        self.action("grants/revoke", id=g["id"])
        self.assertEqual(self.request("GET", "/v1/memory/search", headers=auth), (200, {"results": []}))
        self.assertTrue(self.request("GET", "/owner/state", headers=self.owner)[1]["audit"])

    def test_browser_cross_site_and_malformed_requests(self):
        self.assertEqual(self.request("GET", "/owner/state", headers={**self.owner, "Host": "external.invalid"})[0], 403)
        self.assertEqual(self.request("POST", "/owner/records", {"title": "Fictional", "body": "Sample"}, {**self.owner, "Origin": "https://external.invalid"})[0], 403)
        self.assertEqual(self.request("GET", "/owner/state", headers={**self.owner, "Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.request("POST", "/owner/records", {"title": []}, self.owner)[0], 400)
        self.assertEqual(self.request("GET", "/../server.py")[0], 404)
        self.assertEqual(self.request("GET", "/v1/memory/search", headers={"Authorization": "Bearer " + "x" * 50})[0], 403)

    def test_explicit_import_and_attachment_boundary(self):
        original = b"\xff\x00synthetic-dat-contents"
        result = self.action("import", filename="example.dat", data_b64=base64.b64encode(original).decode(), mode="original")
        record = result["records"][0]
        self.assertEqual(record["attachment"]["size"], len(original))
        self.assertNotIn("data", record["attachment"])
        self.assertNotIn("synthetic-dat-contents", record["body"])
        path = "/owner/attachment/" + record["id"]
        self.assertEqual(self.request("GET", path, headers=self.owner), (200, original))
        self.assertEqual(self.request("GET", path)[0], 403)
        a = self.action("agents", name="Fictional assistant")
        auth = {"Authorization": "Bearer " + a["token"]}
        self.assertEqual(self.request("GET", path, headers=auth)[0], 403)
        self.assertEqual(self.request("GET", "/v1/memory/search", headers=auth), (200, {"results": []}))
        envelope = {"schema_version": 1, "records": [{"title": "Fictional conversation", "body": "A: test", "provenance": {"source_name": "Example archive", "source_type": "chat", "external_id": "sample-42"}}]}
        imported = self.action("import", filename="example.json", data_b64=base64.b64encode(json.dumps(envelope).encode()).decode(), mode="records")["records"][0]
        self.assertEqual(imported["provenance"]["external_id"], "sample-42")
        state = self.request("GET", "/owner/state", headers=self.owner)[1]
        self.assertEqual(len(state["records"]), 2)
        self.assertEqual(self.request("POST", "/owner/import", {"filename": "fake.dat", "data_b64": "invalid!", "mode": "records"}, self.owner)[0], 400)
        self.assertEqual(self.request("GET", "/v1/memory/search?q=Example", headers=auth), (200, {"results": []}))
        self.action("records/delete", id=record["id"])
        self.assertEqual(self.request("GET", path, headers=self.owner)[0], 404)

    def test_agent_independent_import_permission_without_read_or_owner_access(self):
        agent = self.action("agents", name="Fictional importer")
        other = self.action("agents", name="Other importer")
        auth = {"Authorization": "Bearer " + agent["token"]}
        auth_other = {"Authorization": "Bearer " + other["token"]}
        payload = {"filename": "example.dat", "data_b64": base64.b64encode(b"\x00\xfffictional original").decode(), "mode": "original"}
        self.assertEqual(self.request("POST", "/v1/memory/import", payload, auth)[0], 403)
        self.assertEqual(self.request("POST", "/v1/memory/import", {"bad": "input"}, auth)[0], 403)
        self.action("agents/import-permission", id=agent["id"], allowed=True)
        self.assertEqual(self.request("POST", "/v1/memory/import", payload, auth_other)[0], 403)
        self.assertEqual(self.request("POST", "/v1/memory/import", payload, auth), (200, {"imported": 1}))
        envelope = {"schema_version": 1, "records": [{"title": "Imported example", "body": "Agent prepared fictional text", "provenance": {"source_name": "fictional chat", "source_type": "chat", "external_id": "sample-1"}}]}
        payload2 = {"filename": "prepared.json", "data_b64": base64.b64encode(json.dumps(envelope).encode()).decode(), "mode": "records"}
        self.assertEqual(self.request("POST", "/v1/memory/import", payload2, auth), (200, {"imported": 1}))
        self.assertEqual(self.request("GET", "/v1/memory/search", headers=auth), (200, {"results": []}))
        state = self.request("GET", "/owner/state", headers=self.owner)[1]
        self.assertEqual(len(state["records"]), 2)
        self.assertEqual(state["grants"], [])
        self.assertTrue(next(a for a in state["agents"] if a["id"] == agent["id"])["can_import"])
        original = next(r for r in state["records"] if r["attachment"])
        self.assertEqual(self.request("GET", "/owner/attachment/" + original["id"], headers=auth)[0], 403)
        self.assertEqual(self.request("GET", "/owner/state", headers=auth)[0], 403)
        self.assertEqual(self.request("POST", "/owner/agents/import-permission", {"id": other["id"], "allowed": True}, auth)[0], 403)
        g = self.action("grants", agent_id=agent["id"], record_id=original["id"], excerpt="Owner-approved fictional excerpt", version=original["version"])
        self.action("agents/import-permission", id=agent["id"], allowed=False)
        self.assertEqual(self.request("POST", "/v1/memory/import", payload2, auth)[0], 403)
        self.assertEqual(self.request("GET", "/v1/memory/item/" + g["id"], headers=auth)[0], 200)
        self.action("agents/import-permission", id=agent["id"], allowed=True)
        self.action("agents/revoke", id=agent["id"])
        self.assertEqual(self.request("POST", "/v1/memory/import", payload2, auth)[0], 403)
        self.assertEqual(self.request("GET", "/owner/state", headers=auth)[0], 403)

    def test_agent_local_file_helper_uses_only_independent_import_permission(self):
        agent = self.action("agents", name="Fictional helper")
        data = b"\x00\xffsynthetic file contents"
        input_file = Path(self.tmp.name) / "sample.dat"
        input_file.write_bytes(data)
        env = {**os.environ, "MNEMOSYNE_AGENT_TOKEN": agent["token"], "MNEMOSYNE_API_URL": self.server.base_url}
        cmd = [sys.executable, "-m", "public_memory.import_client", "--mode", "original", str(input_file)]
        denied = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        self.assertNotEqual(denied.returncode, 0)
        self.assertNotIn(agent["token"], denied.stdout + denied.stderr)
        self.assertNotIn(str(input_file), denied.stdout + denied.stderr)
        self.action("agents/import-permission", id=agent["id"], allowed=True)
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"imported": 1})
        self.assertNotIn(agent["token"], result.stdout + result.stderr)
        state = self.request("GET", "/owner/state", headers=self.owner)[1]
        self.assertEqual(len(state["records"]), 1)
        self.assertEqual(state["records"][0]["imported_by_agent_id"], agent["id"])
        self.assertEqual(self.request("GET", "/owner/attachment/"+state["records"][0]["id"], headers=self.owner), (200, data))

    def test_static_ui_public_but_state_not_public(self):
        code, html = self.request("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn(b"<html", html.lower())
        self.assertNotIn(self.server.owner_token.encode(), html)


if __name__ == "__main__":
    unittest.main()





