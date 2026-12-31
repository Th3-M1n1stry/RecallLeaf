from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from public_memory.store import MemoryStore, MAX_BODY, MAX_EXCERPT


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "owner.sqlite"
        self.store = MemoryStore(self.path)

    def test_default_deny_and_token_storage(self):
        self.assertEqual(self.store.list_records(), [])
        record = self.store.create("Hidden title", "Hidden body", ["hidden-tag"])
        agent = self.store.create_agent("Reader")
        other = self.store.create_agent("Reader")
        self.assertNotEqual(agent["token"], other["token"])
        self.assertEqual(self.store.search(agent["token"]), [])
        self.assertEqual(self.store.search(agent["token"], "Hidden"), [])
        self.assertIsNone(self.store.read(agent["token"], record["id"]))
        for token in ("", "fake", None, "非ASCII"):
            with self.assertRaises(PermissionError):
                self.store.search(token)
        with closing(sqlite3.connect(self.path)) as db:
            hashes = [row[0] for row in db.execute("SELECT token_hash FROM agents")]
        self.assertIn(hashlib.sha256(agent["token"].encode()).hexdigest(), hashes)
        self.assertNotIn(agent["token"].encode(), self.path.read_bytes())
        self.assertNotIn("token", self.store.list_agents()[0])
        self.assertEqual(sum(x["outcome"] == "denied" for x in self.store.audit_log()), 4)

    def test_independent_excerpts_and_agent_isolation(self):
        a = self.store.create_agent("A")
        b = self.store.create_agent("B")
        r = self.store.create("Hidden title", "Hidden original", ["hidden-tag"])
        a_grant = self.store.grant(a["id"], r["id"], "A's 摘要 100%")
        b_grant = self.store.grant(b["id"], r["id"], "B's separate excerpt")
        self.assertNotEqual(a_grant, b_grant)
        self.assertEqual(self.store.search(a["token"]), [{"grant_id": a_grant, "excerpt": "A's 摘要 100%"}])
        self.assertEqual(self.store.search(a["token"], "a'S"), self.store.search(a["token"]))
        self.assertEqual(self.store.search(a["token"], "%"), self.store.search(a["token"]))
        for term in ("Hidden title", "Hidden original", "hidden-tag", "B's"):
            self.assertEqual(self.store.search(a["token"], term), [])
        self.assertIsNone(self.store.read(a["token"], b_grant))
        self.assertIsNone(self.store.read(a["token"], "a"*32))
        self.assertEqual(self.store.read(b["token"], b_grant)["excerpt"], "B's separate excerpt")

    def test_revocation_and_version_invalidation(self):
        a = self.store.create_agent("A")
        b = self.store.create_agent("B")
        r = self.store.create("Private", "Original", [])
        first = self.store.grant(a["id"], r["id"], "First version")
        second = self.store.grant(b["id"], r["id"], "Another excerpt")
        peer = MemoryStore(self.path)
        self.assertEqual(len(peer.list_grants()), 2)
        r = peer.update(r["id"], "Private revised", "Revised", [], expected_version=r["version"])
        self.assertEqual(r["version"], 2)
        self.assertEqual(self.store.search(a["token"]), [])
        self.assertIsNone(self.store.read(b["token"], second))
        self.assertEqual(self.store.list_grants(), [])
        with self.assertRaises(ValueError):
            self.store.grant(a["id"], r["id"], "Old", expected_version=1)
        current = self.store.grant(a["id"], r["id"], "New")
        self.assertNotEqual(current, first)
        self.assertTrue(peer.revoke_grant(current))
        self.assertIsNone(self.store.read(a["token"], current))
        current = self.store.grant(a["id"], r["id"], "Reauthorized")
        self.assertTrue(peer.revoke_agent(a["id"]))
        self.assertTrue(next(x for x in self.store.list_agents() if x["id"] == a["id"])["revoked"])
        with self.assertRaises(PermissionError):
            self.store.read(a["token"], current)
        with self.assertRaises(KeyError):
            self.store.grant(a["id"], r["id"], "Forbidden")
        current = self.store.grant(b["id"], r["id"], "Last")
        self.assertTrue(peer.delete(r["id"]))
        self.assertIsNone(self.store.read(b["token"], current))
        self.assertIsNone(self.store.get(r["id"]))
        self.assertFalse(self.store.delete(r["id"]))
        self.assertEqual(self.store.list_grants(), [])

    def test_boundaries_and_audit_no_content(self):
        a = self.store.create_agent("A")
        r = self.store.create("test", "汉" * MAX_BODY, ["tag", "tag"])
        self.assertEqual(r["tags"], ["tag"])
        with self.assertRaises(ValueError):
            self.store.create("test", "a"*(MAX_BODY+1))
        with self.assertRaises(ValueError):
            self.store.create("test", "\x00")
        with self.assertRaises(ValueError):
            self.store.grant(a["id"], r["id"], "x"*(MAX_EXCERPT+1))
        with self.assertRaises(ValueError):
            self.store.grant(a["id"], r["id"], " ")
        with self.assertRaises(ValueError):
            self.store.search(a["token"], "x"*257)
        with self.assertRaises(ValueError):
            self.store.search(a["token"], limit=101)
        gid = self.store.grant(a["id"], r["id"], "密" * MAX_EXCERPT)
        self.assertEqual(len(self.store.search(a["token"], "密")[0]["excerpt"]), MAX_EXCERPT)
        self.assertTrue(self.store.revoke(a["id"], r["id"]))
        actions = [x["action"] for x in self.store.audit_log()]
        for action in ("grant.allow", "agent.read", "agent.search", "grant.revoke"):
            self.assertIn(action, actions)
        log = repr(self.store.audit_log())
        self.assertNotIn("密", log)
        self.assertNotIn("汉", log)
        self.assertNotIn(a["token"], log)
        self.assertIsNone(self.store.read(a["token"], gid))


    def test_provenance_import_and_atomic_validation(self):
        self.assertEqual(self.store.list_records(), [])
        agent = self.store.create_agent("Assistant")
        sample = {"source_name": "Notebook export", "source_type": "md", "external_id": "entry-9"}
        rows = self.store.import_records([
            {"title": "Imported one", "body": "Original", "tags": ["sample"], "provenance": sample},
            {"title": "Imported two", "body": "", "provenance": {
                "source_name": "Chat backup", "source_type": "chat"}},
        ])
        self.assertEqual(rows[0]["provenance"], sample)
        self.assertEqual(rows[1]["provenance"]["external_id"], None)
        self.assertEqual(self.store.get(rows[0]["id"])["provenance"], sample)
        self.assertEqual(self.store.search(agent["token"]), [])
        self.store.grant(agent["id"], rows[0]["id"], "Independent excerpt")
        self.assertEqual(self.store.search(agent["token"], "Notebook export"), [])
        self.assertNotIn("provenance", self.store.search(agent["token"])[0])
        amended = self.store.update(rows[0]["id"], "Amended", "New body")
        self.assertEqual(amended["provenance"], sample)
        self.assertIsNone(self.store.create("Manual", "")["provenance"])
        count = len(self.store.list_records())
        for bad in (
            {"title": "bad"},
            {"title": "bad", "body": "", "provenance": {"source_name": "Name", "source_type": "unknown"}},
            {"title": "bad", "body": "", "provenance": {"source_name": "C:\\Private\\Diary", "source_type": "txt"}},
            {"title": "bad", "body": "", "token": "not a record field"},
        ):
            with self.assertRaises(ValueError):
                self.store.import_records([{"title": "Would otherwise import", "body": "first"}, bad])
            self.assertEqual(len(self.store.list_records()), count)
        self.assertEqual(sum(x["action"] == "record.import" for x in self.store.audit_log()), 2)

    def test_import_rolls_back_database_failure(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TRIGGER reject_record BEFORE INSERT ON records
                WHEN NEW.title = 'Synthetic failure'
                BEGIN SELECT RAISE(ABORT,'test database failure'); END;
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.import_records([
                {"title": "Synthetic success", "body": "first"},
                {"title": "Synthetic failure", "body": "second"},
            ])
        self.assertEqual(self.store.list_records(), [])
        self.assertFalse(any(x["action"] == "record.import" for x in self.store.audit_log()))

    def test_open_initial_public_database(self):
        old_path = Path(self.tmp.name) / "old.sqlite"
        with closing(sqlite3.connect(old_path)) as db:
            db.executescript("""
                PRAGMA application_id=1296978005;
                CREATE TABLE records (
                    id TEXT PRIMARY KEY,title TEXT NOT NULL,body TEXT NOT NULL,tags TEXT NOT NULL,
                    version INTEGER NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL
                );
                INSERT INTO records VALUES('test','Public example','Existing body','[]',1,'time','time');
            """)
        migrated = MemoryStore(old_path)
        self.assertIsNone(migrated.get("test")["provenance"])
        self.assertEqual(migrated.create("New", "new")["title"], "New")

    def test_attachment_owner_only_and_cascade(self):
        data = b"original synthetic bytes\x00\xff"
        agent = self.store.create_agent("Reader")
        first = self.store.import_records([
            {"title": "Original", "body": "Description",
             "attachment": {"filename": "example.dat", "media_type": "application/octet-stream", "data": data}}
        ])[0]
        meta = first["attachment"]
        self.assertEqual(meta["size"], len(data))
        self.assertEqual(meta["sha256"], hashlib.sha256(data).hexdigest())
        self.assertNotIn("data", meta)
        self.assertEqual(self.store.get_attachment(first["id"])["data"], data)
        self.assertEqual(self.store.list_records()[0]["attachment"], meta)
        self.assertEqual(first["version"], 1)
        gid = self.store.grant(agent["id"], first["id"], "Description only")
        self.assertEqual(self.store.read(agent["token"], gid), {"grant_id": gid, "excerpt": "Description only"})
        self.assertEqual(self.store.search(agent["token"], "original synthetic bytes"), [])
        self.store.save_attachment(first["id"], "second.bin", "application/octet-stream", b"new")
        self.assertIsNone(self.store.read(agent["token"], gid))
        self.assertEqual(self.store.get(first["id"])["version"], 2)
        self.assertEqual(self.store.get_attachment(first["id"])["data"], b"new")
        self.store.delete(first["id"])
        self.assertIsNone(self.store.get_attachment(first["id"]))
        self.assertEqual(self.store.list_records(), [])

    def test_attachment_import_validation_is_atomic(self):
        for attachment in (
            {"filename": "../secret.bin", "media_type": "application/octet-stream", "data": b"test"},
            {"filename": "record.bin", "media_type": "invalid type", "data": b"test"},
            {"filename": "record.bin", "media_type": "application/octet-stream", "data": "text"},
            {"filename": "record.bin", "media_type": "application/octet-stream", "data": b"x"*(8*1024*1024+1)},
        ):
            with self.assertRaises(ValueError):
                self.store.import_records([
                    {"title": "Would be imported", "body": "test"},
                    {"title": "Bad attachment", "body": "", "attachment": attachment},
                ])
            self.assertEqual(self.store.list_records(), [])
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TRIGGER reject_attachment BEFORE INSERT ON attachments
                BEGIN SELECT RAISE(ABORT,'simulated attachment failure'); END;
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.import_records([
                {"title": "Ordinary", "body": "first"},
                {"title": "Original", "body": "", "attachment": {
                    "filename": "file.bin", "media_type": "application/octet-stream", "data": b"original"}},
            ])
        self.assertEqual(self.store.list_records(), [])

    def test_agent_import_permissions_and_provenance(self):
        a = self.store.create_agent("Writer")
        b = self.store.create_agent("Reader")
        owner = self.store.create("Owner secret", "Local body")
        peer = MemoryStore(self.path)
        fixture = [{"title": "Imported", "body": "Independent body", "provenance": {
            "source_name": "Synthetic agent export", "source_type": "chat", "external_id": "source-1"},
            "attachment": {"filename": "capture.dat", "media_type": "application/octet-stream", "data": b"example"}}]
        self.assertFalse(a["can_import"])
        for token in (a["token"], b["token"], "fake"):
            with self.assertRaises(PermissionError):
                self.store.agent_import_records(token, fixture)
        with self.assertRaises(PermissionError):
            self.store.check_import_permission(a["token"])
        self.assertEqual(len(self.store.list_records()), 1)
        self.assertTrue(peer.set_import_permission(a["id"], True))
        self.assertTrue(self.store.check_import_permission(a["token"]))
        count = self.store.agent_import_records(a["token"], fixture)
        self.assertIs(type(count), int)
        self.assertEqual(count, 1)
        imported = next(x for x in self.store.list_records() if x["title"] == "Imported")
        self.assertEqual(imported["imported_by_agent_id"], a["id"])
        self.assertEqual(imported["provenance"], fixture[0]["provenance"])
        self.assertEqual(self.store.get_attachment(imported["id"])["data"], b"example")
        self.assertEqual(self.store.search(a["token"]), [])
        self.assertEqual(self.store.search(b["token"]), [])
        self.assertIsNone(self.store.read(a["token"], imported["id"]))
        self.assertIsNone(self.store.read(a["token"], owner["id"]))
        self.assertEqual(self.store.list_grants(), [])
        grant = self.store.grant(a["id"], owner["id"], "Authorized old excerpt")
        self.assertTrue(peer.set_import_permission(a["id"], False))
        with self.assertRaises(PermissionError):
            self.store.agent_import_records(a["token"], fixture)
        self.assertEqual(self.store.read(a["token"], grant)["excerpt"], "Authorized old excerpt")
        self.assertTrue(peer.set_import_permission(a["id"], True))
        self.assertTrue(self.store.check_import_permission(a["token"]))
        self.assertTrue(peer.revoke_agent(a["id"]))
        self.assertFalse(peer.set_import_permission(a["id"], True))
        with self.assertRaises(PermissionError):
            self.store.agent_import_records(a["token"], fixture)
        self.assertFalse(next(x for x in self.store.list_agents() if x["id"] == a["id"])["can_import"])
        self.assertEqual(len(self.store.list_records()), 2)
        audit = self.store.audit_log()
        imports = [x for x in audit if x["action"] == "record.import.agent"]
        self.assertEqual(len(imports), 1)
        self.assertEqual(imports[0]["agent_id"], a["id"])
        self.assertEqual(imports[0]["record_id"], imported["id"])
        self.assertTrue(any(x["action"] == "agent.import" and x["outcome"] == "denied" for x in audit))
        self.assertNotIn(a["token"], repr(audit))
        self.assertNotIn("Independent body", repr(audit))

    def test_agent_import_atomic_rollback(self):
        agent = self.store.create_agent("Writer")
        self.store.set_import_permission(agent["id"], True)
        with self.assertRaises(ValueError):
            self.store.agent_import_records(agent["token"], [
                {"title": "First", "body": "first"},
                {"title": "Bad", "body": "", "id": "cannot choose existing ID"},
            ])
        self.assertEqual(self.store.list_records(), [])
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TRIGGER reject_agent_attachment BEFORE INSERT ON attachments
                BEGIN SELECT RAISE(ABORT,'synthetic failure'); END;
            """)
        with self.assertRaisesRegex(RuntimeError, "^agent import failed$"):
            self.store.agent_import_records(agent["token"], [
                {"title": "Ordinary", "body": "first"},
                {"title": "Original", "body": "", "attachment": {
                    "filename": "file.bin", "media_type": "application/octet-stream", "data": b"original"}},
            ])
        self.assertEqual(self.store.list_records(), [])
        actions = [x for x in self.store.audit_log() if x["action"] == "agent.import"]
        self.assertEqual({x["outcome"] for x in actions}, {"invalid_request", "failed"})

    def test_existing_agent_import_permission_migrates_off(self):
        old_path = Path(self.tmp.name) / "old-agent.sqlite"
        token = "synthetic-existing-token"
        with closing(sqlite3.connect(old_path)) as db:
            db.executescript("""
                PRAGMA application_id=1296978005;
                CREATE TABLE agents (
                  id TEXT PRIMARY KEY,name TEXT NOT NULL,token_hash TEXT UNIQUE NOT NULL,
                  created_at TEXT NOT NULL,revoked_at TEXT
                );
            """)
            db.execute("INSERT INTO agents VALUES(?,?,?,?,NULL)", (
                "old", "Old reader", hashlib.sha256(token.encode()).hexdigest(), "time"))
            db.commit()
        old = MemoryStore(old_path)
        self.assertFalse(old.list_agents()[0]["can_import"])
        with self.assertRaises(PermissionError):
            old.agent_import_records(token, [{"title": "test", "body": ""}])

if __name__ == "__main__":
    unittest.main()





