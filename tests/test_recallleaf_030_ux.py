"""RecallLeaf 0.3.0 consumer UX, UI-to-backend contract, and launcher regression suite.

Verifies:
1. Version alignment (0.3.0 across public_memory, recallleaf, pyproject.toml, MCP serverInfo, /owner/state).
2. Safe demo lifecycle: load fictional demo archive -> add user record -> /owner/demo/clear deletes ONLY
   records tagged "演示样本" while preserving user records untouched.
3. Local static Web Sync UX safety: empty export_dir defaults to <db_dir>/web_sync_export; exporting while
   disabled or paused returns HTTP 409 (not 403, never locking out the owner UI session).
4. Enriched /owner/snapshots/restore-command returns data_path and 3-step plain-Chinese steps[].
5. Friendly Chinese stderr guidance in snapshot CLI (while stdout stays pure JSON).
6. All 7 UI-to-backend contract fixes from 0.2.0:
   - privacy_overview real schema (summary / channels / agents) + posture banner & scenario presets
   - source_reliability enum alignment (original / supplement / derived / unverified; no invalid summary/inferred)
   - 4-axis evidence pin UI matches backend version_binding_status (unpinned_legacy, pinned_mismatch, etc.)
   - threads directory reads first_title / first_at / last_at / gap_count / participants / has_attachments
     + continue-reading bookmark strip
   - batch operations render operation_type / summary / affected_count / skipped_protected_count / channels / undone
   - privacy rules & presets read plural criteria fields and builtin flag
   - centralized friendlyError() translator & disabled web-sync UI guard
7. Launcher scripts (Start-RecallLeaf.cmd, start-recallleaf.sh) and console shortcuts (o/s/h/q).
8. Strict browser-check.cjs DOM ID, button label, and zero-storage/zero-innerHTML contract parity.
"""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import public_memory
import recallleaf
from public_memory import mcp, mcp_http, server, snapshot as snapshot_mod


def _http_json(port: int, method: str, path: str, payload=None, headers: dict | None = None):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if payload is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            parsed = json.loads(body) if body else {}
        except ValueError:
            parsed = {"raw": body}
        return exc.code, parsed


class TestRecallLeaf030VersionAndLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="recallleaf-030-")
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "beta030.sqlite3"
        self.srv = server.MemoryHTTPServer(self.db_path, 0)
        self.addCleanup(self.srv.server_close)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.srv.shutdown)
        self.port = self.srv.server_port
        self.hdr = {"X-Owner-Token": self.srv.owner_token}

    def test_version_alignment_030(self):
        self.assertEqual(public_memory.__version__, "0.4.0")
        self.assertEqual(recallleaf.__version__, "0.4.0")
        pyproject = (REPO_ROOT / "pyproject.toml").read_text("utf-8")
        self.assertIn('version = "0.4.0"', pyproject)

        code, state = _http_json(self.port, "GET", "/owner/state", headers=self.hdr)
        self.assertEqual(code, 200)
        self.assertEqual(state["runtime"]["version"], "0.4.0")

        dummy_api = mcp.LocalAPI("http://127.0.0.1:8765", "synthetic-token-030-check")
        session = mcp.Session(dummy_api)
        init = session.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
        )
        self.assertEqual(init["result"]["serverInfo"]["version"], "0.4.0")

        agent = self.srv.store.create_agent("合成测试助手030", trust_zone="local_stdio")
        status, body, _ = mcp_http.handle_mcp_http_request(
            self.srv.store,
            agent["token"],
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
            via_remote=False,
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["result"]["serverInfo"]["version"], "0.4.0")

    def test_demo_load_and_safe_clear_preserves_user_records(self):
        # 1. Load fictional demo archive ("青杉手账")
        code, loaded = _http_json(self.port, "POST", "/owner/demo/load", {}, self.hdr)
        self.assertEqual(code, 200)
        demo_count = int(loaded.get("loaded_count", 0))
        self.assertEqual(demo_count, 7)
        self.assertFalse(loaded.get("already_loaded"))

        # 2. User writes their own personal record (without "演示样本" tag)
        code_u, user_rec = _http_json(
            self.port,
            "POST",
            "/owner/records",
            {
                "title": "我的真实个人随笔（合成测试）",
                "body": "这是机主亲自写下的记录，清理演示样本时绝不能被删掉。",
                "tags": ["生活", "重要"],
                "folder": "私人随笔",
                "source_reliability": "original",
            },
            self.hdr,
        )
        self.assertEqual(code_u, 200)
        user_id = user_rec["id"]

        # 3. Clear fictional demo archive via POST /owner/demo/clear
        code_c, cleared = _http_json(self.port, "POST", "/owner/demo/clear", {}, self.hdr)
        self.assertEqual(code_c, 200)
        self.assertEqual(cleared.get("removed"), demo_count)
        self.assertEqual(cleared.get("remaining_records"), 1)

        # 4. User record remains completely intact; zero demo records left
        code_s, state = _http_json(self.port, "GET", "/owner/state", headers=self.hdr)
        self.assertEqual(code_s, 200)
        ids = [r["id"] for r in state["records"]]
        self.assertIn(user_id, ids)
        self.assertEqual(len(ids), 1)
        self.assertFalse(any("演示样本" in (r.get("tags") or []) for r in state["records"]))

        # 5. Calling clear again is idempotent (0 removed)
        code_c2, cleared2 = _http_json(self.port, "POST", "/owner/demo/clear", {}, self.hdr)
        self.assertEqual(code_c2, 200)
        self.assertEqual(cleared2.get("removed"), 0)
        self.assertEqual(cleared2.get("remaining_records"), 1)

    def test_web_sync_default_export_dir_and_409_non_lockout(self):
        # 1. Default export while disabled must return HTTP 409 (not 403) so owner UI never locks out
        code_disabled, body_disabled = _http_json(self.port, "POST", "/owner/web-sync/export", {}, self.hdr)
        self.assertEqual(code_disabled, 409)
        self.assertEqual(body_disabled.get("error"), "web_sync_disabled")

        # 2. Enabling web sync with empty export_dir defaults to <db_dir>/web_sync_export
        code_cfg, cfg = _http_json(
            self.port,
            "POST",
            "/owner/web-sync/config",
            {"enabled": True, "export_dir": ""},
            self.hdr,
        )
        self.assertEqual(code_cfg, 200)
        expected_dir = str((self.db_path.parent / "web_sync_export").resolve())
        self.assertEqual(cfg.get("export_dir"), expected_dir)
        self.assertTrue(cfg.get("enabled"))

        # 3. Export succeeds into default directory without requiring manual path input
        code_exp, exp = _http_json(self.port, "POST", "/owner/web-sync/export", {}, self.hdr)
        self.assertEqual(code_exp, 200)
        self.assertEqual(exp.get("export_dir"), expected_dir)
        self.assertTrue((Path(expected_dir) / "recallleaf-web-sync-manifest.json").is_file())
        self.assertTrue((Path(expected_dir) / "archive-export.json").is_file())
        self.assertTrue((Path(expected_dir) / "index.html").is_file())

        # 4. Under global kill switch, export returns 409 kill_switch_paused (not 403)
        code_ks, _ = _http_json(
            self.port,
            "POST",
            "/owner/kill-switch",
            {"paused": True, "reason": "合成演练暂停"},
            self.hdr,
        )
        self.assertEqual(code_ks, 200)
        code_paused, body_paused = _http_json(self.port, "POST", "/owner/web-sync/export", {}, self.hdr)
        self.assertEqual(code_paused, 409)
        self.assertEqual(body_paused.get("error"), "kill_switch_paused")

        # 5. Purge default export directory works cleanly
        code_p, purged = _http_json(self.port, "POST", "/owner/web-sync/purge", {}, self.hdr)
        self.assertEqual(code_p, 200)
        self.assertEqual(purged.get("export_dir"), expected_dir)
        self.assertFalse((Path(expected_dir) / "recallleaf-web-sync-manifest.json").exists())

    def test_snapshot_restore_command_includes_data_path_and_steps(self):
        code_mk, snap = _http_json(
            self.port, "POST", "/owner/snapshots/create", {"note": "0.3.0 回退引导测试"}, self.hdr
        )
        self.assertEqual(code_mk, 200)
        snap_id = snap["id"]

        code_cmd, info = _http_json(
            self.port, "GET", f"/owner/snapshots/restore-command?id={snap_id}", headers=self.hdr
        )
        self.assertEqual(code_cmd, 200)
        self.assertEqual(info["id"], snap_id)
        self.assertEqual(info["data_path"], str(self.db_path))
        self.assertIn("--data", info["command"])
        self.assertIn(str(self.db_path), info["command"])
        self.assertIsInstance(info.get("steps"), list)
        self.assertEqual(len(info["steps"]), 3)
        self.assertTrue(any("停止" in step or "关闭" in step for step in info["steps"]))

    def test_snapshot_cli_friendly_chinese_stderr_with_pure_json_stdout(self):
        # 1. Attempting restore while server holds exclusive lock prints Chinese guidance on stderr
        proc_busy = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "recallleaf.snapshot",
                "restore",
                "nonexistent-snap-030",
                "--data",
                str(self.db_path),
                "--yes",
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc_busy.returncode, 1)
        self.assertIn("无法恢复", proc_busy.stderr)
        self.assertIn("Snapshot error:", proc_busy.stderr)

        # 2. Verify command on nonexistent snapshot prints pure JSON on stdout
        proc_ver = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "recallleaf.snapshot",
                "verify",
                "nonexistent-snap-030",
                "--data",
                str(self.db_path),
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc_ver.returncode, 1)
        parsed = json.loads(proc_ver.stdout)
        self.assertEqual(parsed.get("ok"), False)

        # 3. Restore without --yes emits friendly Chinese reminder on stderr and exits 2
        proc_noyes = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "recallleaf.snapshot",
                "restore",
                "nonexistent-snap-030",
                "--data",
                str(self.db_path),
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc_noyes.returncode, 2)
        self.assertIn("--yes", proc_noyes.stderr)
        self.assertIn("请先停止", proc_noyes.stderr)

    def test_privacy_overview_and_reliability_enum_end_to_end(self):
        # All 4 valid source_reliability values accepted by backend
        for rel in ("original", "supplement", "derived", "unverified"):
            code, rec = _http_json(
                self.port,
                "POST",
                "/owner/records",
                {
                    "title": f"可信度测试-{rel}",
                    "body": f"用于核验枚举值 {rel} 的合成记录。",
                    "source_reliability": rel,
                    "folder": "枚举校验",
                },
                self.hdr,
            )
            self.assertEqual(code, 200, f"failed for source_reliability={rel}: {rec}")
            self.assertEqual(rec["source_reliability"], rel)

        # Privacy overview payload shape matches what 0.3.0 UI consumes
        code_ov, ov = _http_json(self.port, "GET", "/owner/privacy/overview", headers=self.hdr)
        self.assertEqual(code_ov, 200)
        self.assertIn("summary", ov)
        self.assertIn("channels", ov)
        self.assertIn("agents", ov)
        self.assertEqual(ov["summary"]["total_records"], 4)
        channel_keys = {c["channel"] for c in ov["channels"]}
        self.assertEqual(channel_keys, {"local_read", "web_sync", "mcp_share", "cloud_analysis"})

        # Built-in permission presets expose `builtin` boolean
        code_pr, pr = _http_json(self.port, "GET", "/owner/privacy/presets", headers=self.hdr)
        self.assertEqual(code_pr, 200)
        presets = pr.get("presets", [])
        self.assertGreaterEqual(len(presets), 3)
        self.assertTrue(any(p.get("builtin") is True for p in presets))

    def test_console_reopen_listener_status_and_help_never_leak_token(self):
        # Create one record so status summary prints real count
        self.srv.store.create("状态检查合成记录", "测试控制台 s/h 快捷指令输出。", ["测试"])
        out = io.StringIO()
        fake_stdin = io.StringIO("s\nh\n")
        orig_stdin = sys.stdin
        try:
            sys.stdin = fake_stdin
            with contextlib.redirect_stdout(out):
                server._start_console_reopen_listener(self.srv)
                # Wait briefly for the daemon thread to drain fake_stdin
                for _ in range(50):
                    if "本机控制台快捷键" in out.getvalue():
                        break
                    threading.Event().wait(0.05)
        finally:
            sys.stdin = orig_stdin

        output = out.getvalue()
        self.assertIn("状态：正常运行", output)
        self.assertIn("记录 1 条", output)
        self.assertIn("本机控制台快捷键", output)
        self.assertNotIn(self.srv.owner_token, output)


class TestRecallLeaf030UIAndLauncherContracts(unittest.TestCase):
    def test_ui_fixes_and_030_consumer_ux_hooks(self):
        html = (REPO_ROOT / "public_memory" / "ui" / "index.html").read_text("utf-8")
        js = (REPO_ROOT / "public_memory" / "ui" / "app.js").read_text("utf-8")
        css = (REPO_ROOT / "public_memory" / "ui" / "style.css").read_text("utf-8")

        # Zero innerHTML/outerHTML, zero browser storage, zero inline SVG tags
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("outerHTML", js)
        self.assertNotIn("localStorage", js)
        self.assertNotIn("sessionStorage", js)
        self.assertNotIn("document.cookie", js)
        self.assertIsNone(re.search(r"<" + r"svg\b", html, re.I))

        # Invalid 0.2.0 reliability enum values must NOT appear in index.html dropdowns
        self.assertNotIn('value="summary"', html)
        self.assertNotIn('value="inferred"', html)
        for valid_rel in ('value="original"', 'value="supplement"', 'value="derived"', 'value="unverified"'):
            self.assertIn(valid_rel, html)

        # New 0.3.0 UX DOM IDs present in index.html
        for dom_id in (
            "demoLoadedBar",
            "clearDemoBtn",
            "archiveDemoBar",
            "clearDemoArchiveBtn",
            "continueReadingStrip",
            "continueReadingBtn",
            "archiveResultCount",
            "clearArchiveSearch",
            "openWizardAfterCreate",
            "connectTestPreview",
            "privacyPostureBanner",
            "privacyScenarioCard",
            "privacyScenarioGrid",
            "restoreGuideDialog",
            "restoreGuideSteps",
            "restoreGuideCmd",
            "copyRestoreGuideCmd",
            "closeRestoreGuide",
        ):
            self.assertIn(f'id="{dom_id}"', html, f"Missing 0.3.0 DOM id #{dom_id}")

        # All 7 UI-to-backend bugfixes verified in app.js
        for needle in (
            "function friendlyError(",
            "/owner/demo/clear",
            "ov.summary",
            "ov.channels",
            "unpinned_legacy",
            "pinned_mismatch",
            "t.first_title",
            "t.gap_count",
            "op.operation_type",
            "op.skipped_protected_count",
            "crit.folders",
            "crit.source_reliabilities",
            "p.builtin",
            "openRestoreGuide",
            "web_sync_disabled",
            "kill_switch_paused",
        ):
            self.assertIn(needle, js, f"Missing 0.3.0 JS symbol/fix: {needle}")

        # New 0.3.0 CSS classes present
        for cls in (
            ".quick-help-box",
            ".continue-strip",
            ".quick-chips",
            ".posture-banner",
            ".scenario-grid",
            ".wizard-steps",
        ):
            self.assertIn(cls, css, f"Missing 0.3.0 CSS rule: {cls}")

    def test_browser_check_cjs_contract_preserved(self):
        html = (REPO_ROOT / "public_memory" / "ui" / "index.html").read_text("utf-8")
        js = (REPO_ROOT / "public_memory" / "ui" / "app.js").read_text("utf-8")

        # Title matches /RecallLeaf/
        self.assertIn("<title>续页 RecallLeaf", html)

        # Exact 5 nav labels preserved
        for nav_label in (">此刻<", ">人生档案<", ">Agent 手记<", ">记忆桥<", ">隐私控制台<"):
            self.assertIn(nav_label, html)

        # Exact browser-check.cjs DOM IDs preserved
        for dom_id in (
            "brandLogoMount",
            "themeCycle",
            "refresh",
            "lock",
            "locked",
            "workspace",
            "newTitle",
            "newBody",
            "newTags",
            "recordList",
            "editTitle",
            "editFeedback",
            "agentName",
            "oneTimeToken",
            "grantAgent",
            "grantRecord",
            "excerpt",
            "importMode",
            "importFile",
            "agentList",
        ):
            self.assertIn(f'id="{dom_id}"', html)

        # Exact browser-check.cjs button labels & messages preserved across HTML/JS
        combined = html + "\n" + js
        for exact_text in (
            "刷新",
            "锁定",
            "记下来",
            "编辑",
            "保存修改",
            "取消",
            "删除",
            "创建独立令牌",
            "我已保存",
            "预览并授权",
            "确认授权",
            "撤回摘要",
            "确认撤回",
            "预览并导入",
            "确认导入",
            "下载原件",
            "开启新增导入",
            "确认开启导入",
            "关闭新增导入",
            "确认关闭导入",
            "撤销助手",
            "确认撤销",
            "确认删除",
            "只保留字节，不提取正文；新建 1 条本机档案。",
            "新增导入：",
            "关闭（默认）",
            "已独立允许",
        ):
            self.assertIn(exact_text, combined, f"browser-check.cjs contract string missing: {exact_text}")

    def test_launchers_and_quick_start_docs_present(self):
        cmd_txt = (REPO_ROOT / "Start-RecallLeaf.cmd").read_text("utf-8")
        win_py_help = (REPO_ROOT / "windows_help" / "python.txt").read_text("utf-8")
        sh_txt = (REPO_ROOT / "start-recallleaf.sh").read_text("utf-8")
        qs_txt = (REPO_ROOT / "docs" / "quick-start.md").read_text("utf-8")

        self.assertIn("chcp 65001", cmd_txt)
        self.assertIn("3.11", cmd_txt)
        self.assertIn("python.org", cmd_txt + "\n" + win_py_help)
        self.assertIn("3.11", sh_txt)
        self.assertIn("Start-RecallLeaf.cmd", qs_txt)
        self.assertIn("清空示例档案", qs_txt)


if __name__ == "__main__":
    unittest.main()
