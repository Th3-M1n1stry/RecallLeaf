"""RecallLeaf (续页) local HTTP boundary. Binds 127.0.0.1 only and never exposes a cloud endpoint.

For opt-in remote Cloud-Agent access over TLS, use the physically isolated
`recallleaf.gateway` (`public_memory.gateway`) process which exposes zero `/owner/*` routes.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import errno
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
from threading import Event, RLock, Thread
import time
from urllib.parse import parse_qs, quote, urlsplit
import webbrowser

from . import __version__
from .importer import MAX_IMPORT_BYTES, prepare_import
from .mcp_http import handle_mcp_http_request
from .privacy_guard import SlidingWindowRateLimiter, scan_outbound_text
from .snapshot import DatabaseServiceLock, create_snapshot, list_snapshots, verify_snapshot
from .store import (
    DEFAULT_BRIEF_MAX_CHARS,
    DEFAULT_RATE_LIMIT,
    IdempotencyConflictError,
    MemoryStore,
    SCHEMA_VERSION,
    SourceConflictError,
    _UNSET,
)

MAX_REQUEST = 12 * 1024 * 1024
MAX_DRAIN_BYTES = 1 * 1024 * 1024
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/brand.js": ("brand.js", "text/javascript; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
UI_DIR = Path(__file__).parent / "ui"

_PORT_BUSY_ERRNOS = frozenset(
    code
    for code in (
        getattr(errno, "EADDRINUSE", None),
        getattr(errno, "EACCES", None),
        10048,  # WSAEADDRINUSE
        10013,  # WSAEACCES (SO_EXCLUSIVEADDRUSE / Windows excluded port range)
    )
    if code is not None
)
_HEADER_NAME_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]{1,128}\Z")
_HEADER_VALUE_RE = re.compile(r"^[\t\x20-\x7E]{0,1024}\Z")


def _is_port_unavailable_error(exc: OSError) -> bool:
    return (
        exc.errno in _PORT_BUSY_ERRNOS
        or getattr(exc, "winerror", None) in _PORT_BUSY_ERRNOS
    )


def _configure_exclusive_bind(sock: socket.socket, *, platform_name: str | None = None) -> None:
    """Enforce exclusive loopback binding on Windows so a second process cannot hijack the port."""
    plat = os.name if platform_name is None else platform_name
    if plat == "nt":
        opt = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if opt is not None:
            sock.setsockopt(socket.SOL_SOCKET, opt, 1)


def _safe_header_pair(name: object, value: object) -> tuple[str, str] | None:
    if not isinstance(name, str) or not isinstance(value, str):
        return None
    if not _HEADER_NAME_RE.fullmatch(name) or not _HEADER_VALUE_RE.fullmatch(value):
        return None
    return name, value


def _runtime_launch_info() -> dict[str, object]:
    pkg_dir = Path(__file__).resolve().parent
    repo_root = pkg_dir.parent
    is_source_tree = (
        (repo_root / "pyproject.toml").is_file()
        and (repo_root / "recallleaf" / "mcp.py").is_file()
    )
    return {
        "install_mode": "source" if is_source_tree else "installed",
        "python_executable": sys.executable,
        "source_root": str(repo_root) if is_source_tree else None,
        "mcp_entry_script": str(pkg_dir / "mcp.py"),
    }


class NotFound(Exception):
    pass


class BadRequest(Exception):
    pass


class TooManyRequests(Exception):
    pass


def _string(body, field, default=None):
    value = body.get(field, default)
    if not isinstance(value, str):
        raise BadRequest(f"{field} must be text")
    return value


def _optional_string(body, field):
    value = body.get(field)
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise BadRequest(f"{field} must be text")
    return value


def _tags(body):
    value = body.get("tags", [])
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",") if part.strip()]
    if not isinstance(value, list) or any(not isinstance(tag, str) for tag in value):
        raise BadRequest("tags must be a list of text values")
    return value


def _version(body, field="version"):
    value = body.get(field)
    if type(value) is not int or value < 1:
        raise BadRequest(f"{field} required")
    return value


def _format_agent_item(value):
    item = {"id": value["grant_id"], "excerpt": value["excerpt"]}
    for key in ("citation", "time_bucket", "record_kind", "brief_slot"):
        if key in value:
            item[key] = value[key]
    return item


def _quote_cli_arg(value: str) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline([value])
    if not value or any(not (ch.isalnum() or ch in "@%+=:,./-_") for ch in value):
        return "'" + value.replace("'", "'\"'\"'") + "'"
    return value


def _load_fictional_demo_archive(store: MemoryStore) -> dict[str, object]:
    """Load an optional, 100% fictional starter archive so first-time users can explore RecallLeaf."""
    existing = [r for r in store.list_records() if "演示样本" in (r.get("tags") or [])]
    if existing:
        return {
            "loaded": 0,
            "loaded_count": 0,
            "already_loaded": True,
            "record_ids": [r["id"] for r in existing],
        }

    raw_note = (
        "青杉手账（CedarNote）秋季编辑部会议纪要（虚构示例原件）\n"
        "时间：2026-09-12 10:30\n"
        "参与：林澄、砚青\n"
        "决定：秋季特辑保留纸质阅读节奏，章节目录控制在 6 篇以内，优先呈现真实手工排版笔记。\n"
    ).encode("utf-8")
    orig_ids = store.import_records(
        [
            {
                "title": "青杉手账秋季会议原件（虚构示例）",
                "body": "保留原始字节的会议纪要示例文件，可用于验证原件版本锚定。",
                "tags": ["演示样本", "青杉手账", "原件"],
                "kind": "fact",
                "source_folder": "青杉手账",
                "participants": ["林澄", "砚青"],
                "source_reliability": "original",
                "occurred_at": "2026-09-12",
                "provenance": {
                    "source_type": "txt",
                    "source_name": "编辑部本地归档",
                    "source_actor_alias": "林澄",
                    "source_conversation_ref": "cedar-autumn-plan",
                },
                "attachment": {
                    "filename": "cedar-autumn-minutes-demo.txt",
                    "media_type": "text/plain",
                    "data": raw_note,
                },
            }
        ]
    )
    orig_id = orig_ids[0]["id"]

    pref = store.create(
        "林澄的日常协作与阅读偏好（虚构示例）",
        "沟通时优先使用简洁中文，避免堆砌工程术语；给出建议前先列出 2-3 个清晰要点，重要结论附上时间背景。",
        ["演示样本", "偏好", "写作"],
        occurred_at="2026-09-01",
        record_kind="reflection",
        source_folder="偏好与习惯",
        participants=["林澄"],
        source_reliability="original",
        provenance={
            "source_type": "md",
            "source_name": "个人习惯手册",
            "source_actor_alias": "林澄",
            "source_conversation_ref": "pref-core",
        },
        continuity={"thread_key": "lincheng-preferences", "sequence_no": 1},
    )
    t1 = store.create(
        "青杉手账秋季特辑：选题方向讨论（1/3）",
        "林澄：秋季号想围绕「慢阅读与纸页温度」展开，你觉得把封面色调定成暖纸白配森林绿怎么样？\n砚青：很贴合主题，比高饱和科技紫耐看得多，长时间读也不累眼。",
        ["演示样本", "青杉手账", "设计"],
        occurred_at="2026-09-12",
        record_kind="fact",
        source_folder="青杉手账",
        participants=["林澄", "砚青"],
        source_reliability="original",
        provenance={
            "source_type": "chat",
            "source_name": "编辑部对话摘录",
            "source_actor_alias": "林澄",
            "source_conversation_ref": "cedar-autumn-plan",
        },
        continuity={"thread_key": "cedar-autumn-plan", "sequence_no": 1},
    )
    t2 = store.create(
        "青杉手账秋季特辑：排版节奏与插图（2/3）",
        "砚青：建议正文行高放宽到 1.65，每页留足呼吸感，不要堆一堆花哨的统计仪表盘。\n林澄：同意，把书页翻角和叶脉做成一个极简标志放在左上角就够了。",
        ["演示样本", "青杉手账", "设计"],
        occurred_at="2026-09-12",
        record_kind="fact",
        source_folder="青杉手账",
        participants=["林澄", "砚青"],
        source_reliability="original",
        provenance={
            "source_type": "chat",
            "source_name": "编辑部对话摘录",
            "source_actor_alias": "砚青",
            "source_conversation_ref": "cedar-autumn-plan",
        },
        continuity={"thread_key": "cedar-autumn-plan", "sequence_no": 2},
    )
    t3 = store.create(
        "青杉手账秋季特辑：最终定稿决议（3/3）",
        "最终拍板：秋季特辑保留纸质阅读节奏，章节目录控制在 6 篇以内，10 月中旬完成校样。",
        ["演示样本", "青杉手账", "决议"],
        occurred_at="2026-09-12",
        record_kind="fact",
        source_folder="青杉手账",
        participants=["林澄", "砚青"],
        source_reliability="original",
        provenance={
            "source_type": "chat",
            "source_name": "编辑部对话摘录",
            "source_actor_alias": "林澄",
            "source_conversation_ref": "cedar-autumn-plan",
        },
        continuity={"thread_key": "cedar-autumn-plan", "sequence_no": 3},
        evidence={
            "original_record_id": orig_id,
            "locator": "line:4",
            "source_quote": "秋季特辑保留纸质阅读节奏，章节目录控制在 6 篇以内",
        },
    )
    unknown_rec = store.create(
        "咖啡馆偶记：待核实归属的摘录（虚构示例）",
        "「十月书展可以在窗边设一个小书签工作台，让读者手写一句话夹进书页里。」（未记录具体发言人，等待机主确认归属）",
        ["演示样本", "书展", "待归属"],
        occurred_at="2026-09-15",
        record_kind="fact",
        source_folder="零散摘录",
        participants=["阿禾"],
        source_reliability="unverified",
        author_attribution_status="unknown",
        provenance={
            "source_type": "other",
            "source_name": "零散剪贴本",
        },
    )
    private_rec = store.create(
        "个人健康与情绪随记（受保护私密示例）",
        "虚构私密记录：这周作息略晚，周末打算彻底离线去林间散步两天，不希望被任何外部 AI 读取或同步。",
        ["演示样本", "私密", "日记"],
        occurred_at="2026-09-18",
        record_kind="reflection",
        source_folder="私密日记",
        participants=["林澄"],
        source_reliability="original",
    )
    store.set_record_privacy_override(
        private_rec["id"],
        "sensitive_exclude",
        reason="演示示例：高敏感私密日记，任何批量授权或规则都不会覆盖此保护",
    )
    created_ids = [
        orig_id,
        pref["id"],
        t1["id"],
        t2["id"],
        t3["id"],
        unknown_rec["id"],
        private_rec["id"],
    ]
    return {
        "loaded": len(created_ids),
        "loaded_count": len(created_ids),
        "already_loaded": False,
        "record_ids": created_ids,
    }


def _clear_fictional_demo_archive(store: MemoryStore) -> dict[str, object]:
    """Remove only fictional starter-archive records tagged `演示样本`, never touching user data."""
    demo_rows = [r for r in store.list_records() if "演示样本" in (r.get("tags") or [])]
    removed = 0
    for row in demo_rows:
        try:
            store.delete(row["id"])
            removed += 1
        except KeyError:
            continue
    remaining = len(store.list_records())
    return {
        "removed": removed,
        "remaining_records": remaining,
    }


class MemoryHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        _configure_exclusive_bind(self.socket)
        super().server_bind()

    def __init__(
        self,
        path: Path,
        port: int = 0,
        *,
        owner_token: str | None = None,
        desktop_hooks: dict | None = None,
    ):
        self._db_service_lock = None
        super().__init__(("127.0.0.1", port), RequestHandler)
        self.db_path = Path(path)
        try:
            self.store = MemoryStore(self.db_path)
            self._db_service_lock = DatabaseServiceLock(self.db_path, exclusive=False)
            self._db_service_lock.acquire()
        except Exception:
            self.server_close()
            raise
        self.owner_token = owner_token or secrets.token_urlsafe(32)
        self.store_lock = RLock()
        self.rate_limiter = SlidingWindowRateLimiter(window_seconds=60.0)
        self.desktop_hooks = dict(desktop_hooks) if isinstance(desktop_hooks, dict) else {}
        self._favicon_bytes = None
        self._ticket_lock = RLock()
        self._launch_tickets: dict[str, float] = {}
        self._serving_active = False
        self._serving_started = Event()
        self._serving_done = Event()
        self._serving_done.set()

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        self._serving_done.clear()
        self._serving_active = True
        self._serving_started.set()
        try:
            super().serve_forever(poll_interval=poll_interval)
        finally:
            self._serving_active = False
            self._serving_done.set()

    def issue_launch_ticket(self, ttl_seconds: float = 30.0) -> str:
        """Issue a single-use, short-lived loopback launch ticket so browser CLI args never carry owner_token."""
        now = time.monotonic()
        ttl = max(5.0, min(120.0, float(ttl_seconds)))
        with self._ticket_lock:
            expired = [k for k, exp in self._launch_tickets.items() if exp <= now]
            for k in expired:
                self._launch_tickets.pop(k, None)
            if len(self._launch_tickets) >= 64:
                oldest = sorted(self._launch_tickets.items(), key=lambda kv: kv[1])[:16]
                for k, _ in oldest:
                    self._launch_tickets.pop(k, None)
            ticket = secrets.token_urlsafe(24)
            self._launch_tickets[ticket] = now + ttl
            return ticket

    def redeem_launch_ticket(self, ticket: object) -> str | None:
        """Atomically redeem a valid unexpired launch ticket for the live owner_token."""
        if not isinstance(ticket, str) or not (16 <= len(ticket) <= 128):
            return None
        now = time.monotonic()
        with self._ticket_lock:
            expired = [k for k, exp in self._launch_tickets.items() if exp <= now]
            for k in expired:
                self._launch_tickets.pop(k, None)
            matched = None
            for candidate in list(self._launch_tickets.keys()):
                if hmac.compare_digest(candidate, ticket):
                    matched = candidate
            if matched is None:
                return None
            self._launch_tickets.pop(matched, None)
            return self.owner_token

    def launch_url(self, *, desktop: bool = False) -> str:
        ticket = self.issue_launch_ticket()
        prefix = f"{self.base_url}/?desktop=1" if desktop else f"{self.base_url}/"
        return f"{prefix}#ticket={ticket}"

    def favicon_bytes(self) -> bytes:
        if self._favicon_bytes is None:
            from .desktop_icon import build_recallleaf_ico

            self._favicon_bytes = build_recallleaf_ico()
        return self._favicon_bytes

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.server_port}"

    def server_close(self):
        lock = getattr(self, "_db_service_lock", None)
        self._db_service_lock = None
        if lock is not None:
            try:
                lock.release()
            except Exception:
                pass
        super().server_close()
        store = getattr(self, "store", None)
        if store is not None and callable(getattr(store, "close", None)):
            store.close()


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "RecallLeafLocal"
    sys_version = ""
    protocol_version = "HTTP/1.0"

    def setup(self):
        super().setup()
        self.connection.settimeout(10)
        self._body_consumed = False

    def log_message(self, *args):
        return

    def _drain_unread_body(self):
        """Drain bounded unread POST bytes before closing so Linux does not emit TCP RST."""
        if self._body_consumed or self.command != "POST":
            return
        values = self.headers.get_all("Content-Length", [])
        if len(values) != 1 or not values[0].isdigit():
            return
        remaining = int(values[0])
        if not 0 < remaining <= MAX_DRAIN_BYTES:
            return
        self._body_consumed = True
        try:
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:
            pass

    def _headers(self, content_type, length, attachment_name=None, extra_headers=None):
        if attachment_name is not None:
            self.send_header(
                "Content-Disposition",
                "attachment; filename*=UTF-8''" + quote(attachment_name, safe=""),
            )
        if extra_headers:
            for k, v in extra_headers.items():
                pair = _safe_header_pair(k, v)
                if pair is not None:
                    self.send_header(pair[0], pair[1])
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; "
            "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        )
        self.end_headers()

    def _respond(self, status, obj, *, extra_headers=None):
        if status >= 400:
            self._drain_unread_body()
        if obj is None:
            self.send_response(status)
            self._headers("application/json; charset=utf-8", 0, extra_headers=extra_headers)
            return
        payload = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self._headers("application/json; charset=utf-8", len(payload), extra_headers=extra_headers)
        self.wfile.write(payload)

    def _validate_boundary(self):
        expected_hosts = {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0].lower() not in expected_hosts:
            raise PermissionError("invalid host")
        if not ipaddress.ip_address(self.client_address[0]).is_loopback:
            raise PermissionError("non-local request")
        origins = self.headers.get_all("Origin", [])
        if origins and (len(origins) != 1 or origins[0] != f"http://{hosts[0].lower()}"):
            raise PermissionError("invalid origin")
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise PermissionError("cross-site request")
        if len(self.path) > 4096 or not self.path.startswith("/") or self.path.startswith("//"):
            raise BadRequest("invalid request target")

    def _owner(self):
        tokens = self.headers.get_all("X-Owner-Token", [])
        if len(tokens) != 1 or not hmac.compare_digest(
            tokens[0].encode("utf-8"), self.server.owner_token.encode("utf-8")
        ):
            raise PermissionError("authorization required")
        if self.headers.get("Authorization") is not None:
            raise PermissionError("mixed credentials")

    def _agent(self):
        auth = self.headers.get_all("Authorization", [])
        if (
            self.headers.get("X-Owner-Token") is not None
            or len(auth) != 1
            or not re.fullmatch(r"Bearer [A-Za-z0-9_.~-]{24,160}", auth[0])
        ):
            raise PermissionError("authorization required")
        return auth[0].split(" ", 1)[1]

    def _enforce_agent_rate_limit(self, token):
        policy = self.server.store.authenticate_agent_policy(token)
        if policy is None:
            return
        allowed, _ = self.server.rate_limiter.allow(
            policy["id"], int(policy.get("max_requests_per_min", DEFAULT_RATE_LIMIT))
        )
        if not allowed:
            self.server.store.record_rate_limit(token)
            raise TooManyRequests("rate limit exceeded")

    def _body(self):
        if self.headers.get("Transfer-Encoding"):
            raise BadRequest("unsupported transfer encoding")
        if self.headers.get_content_type() != "application/json":
            raise BadRequest("expected application/json")
        values = self.headers.get_all("Content-Length", [])
        if len(values) != 1 or not values[0].isdigit():
            raise BadRequest("invalid content length")
        length = int(values[0])
        if not 0 < length <= MAX_REQUEST:
            raise BadRequest("request exceeds limit")
        self._body_consumed = True
        value = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(value, dict):
            raise BadRequest("expected an object")
        return value

    def _desktop_info(self, *, include_paths: bool = False):
        hooks = getattr(self.server, "desktop_hooks", None) or {}
        fn = hooks.get("info")
        if callable(fn):
            try:
                info = dict(fn(include_paths=include_paths))
            except TypeError:
                info = dict(fn())
            if not include_paths:
                info.pop("db_path", None)
                info.pop("data_dir", None)
                info.pop("staged_import_files", None)
            info.setdefault("active", bool(info.get("desktop_mode", False)))
            info.setdefault("restore_wizard_available", bool(info.get("active", False)))
            info.setdefault("staged_imports", 0)
            return info
        prefs = self.server.store.get_ui_preferences()
        info = {
            "active": False,
            "desktop_mode": False,
            "version": __version__,
            "window_backend": "browser",
            "tray_active": False,
            "tray_backend": "none",
            "close_behavior": prefs.get("close_behavior", "tray"),
            "restore_wizard_available": False,
            "staged_imports": 0,
        }
        if include_paths:
            dbp = self.server.db_path.resolve()
            info["db_path"] = str(dbp)
            info["data_dir"] = str(dbp.parent)
            info["staged_import_files"] = []
        return info

    def _state(self):
        s = self.server.store
        dbp = self.server.db_path
        aid = s.get_archive_id()
        db_label = f"{dbp.parent.name}/{dbp.name}" if dbp.parent.name else dbp.name
        launch = _runtime_launch_info()
        try:
            uses_default_db = dbp.resolve() == default_database().resolve()
        except OSError:
            uses_default_db = False
        records = s.list_records()
        notes = s.list_notes()
        note_grants = s.list_note_grants()
        overrides = s.list_record_privacy_overrides()
        threads = s.list_threads(preloaded_records=records)
        snaps = list_snapshots(dbp, archive_id=aid)
        desktop_info = self._desktop_info(include_paths=False)
        health = s.system_health()
        health["backups"] = {
            "count": len(snaps),
            "latest_id": snaps[0].get("id") if snaps else None,
            "latest_created_at": snaps[0].get("created_at") if snaps else None,
        }
        health["desktop"] = desktop_info
        return {
            "records": records,
            "agents": s.list_agents(),
            "grants": s.list_grants(),
            "notes": notes,
            "note_grants": note_grants,
            "scoped_tokens": s.list_scoped_tokens(),
            "audit": s.audit_log(limit=100),
            "kill_switch": s.get_kill_switch(),
            "snapshots": snaps,
            "source_conflicts": s.list_source_conflicts(preloaded_records=records),
            "privacy_rules": s.list_privacy_rules(),
            "privacy_overrides": overrides,
            "permission_presets": s.list_permission_presets(),
            "privacy_overview": s.privacy_overview(preloaded_records=records),
            "library_summary": s.library_summary(
                preloaded_records=records,
                preloaded_threads=threads,
                preloaded_notes=notes,
                preloaded_note_grants=note_grants,
                preloaded_overrides=overrides,
            ),
            "system_health": health,
            "threads": threads,
            "batch_privacy_ops": s.list_batch_privacy_ops(limit=15),
            "web_sync": s.get_web_sync_config(),
            "ui_preferences": s.get_ui_preferences(),
            "desktop": desktop_info,
            "runtime": {
                "version": __version__,
                "schema_version": SCHEMA_VERSION,
                "archive_id": aid,
                "uses_default_db": uses_default_db,
                "port": self.server.server_port,
                "db_label": db_label,
                **launch,
            },
        }

    def _get(self, route):
        s = self.server.store
        if route.path == "/favicon.ico" and not route.query:
            payload = self.server.favicon_bytes()
            self.send_response(200)
            self._headers("image/x-icon", len(payload))
            self.wfile.write(payload)
            return None
        if route.path in ASSETS and (
            not route.query or (route.path == "/" and route.query == "desktop=1")
        ):
            name, content_type = ASSETS[route.path]
            candidate = UI_DIR / name
            if not candidate.is_file():
                raise NotFound
            payload = candidate.read_bytes()
            self.send_response(200)
            self._headers(content_type, len(payload))
            self.wfile.write(payload)
            return None
        m_att_preview = re.fullmatch(r"/owner/attachment/([a-zA-Z0-9_-]{1,100})/preview", route.path)
        if m_att_preview and not route.query:
            self._owner()
            preview = s.get_attachment_preview(m_att_preview.group(1))
            if preview is None:
                raise NotFound
            return preview
        m_attachment = re.fullmatch(r"/owner/attachment/([a-zA-Z0-9_-]{1,100})", route.path)
        if m_attachment and not route.query:
            self._owner()
            item = s.get_attachment(m_attachment.group(1))
            if item is None:
                raise NotFound
            self.send_response(200)
            self._headers("application/octet-stream", len(item["data"]), item["filename"])
            self.wfile.write(item["data"])
            return None
        if route.path == "/owner/ui/backdrop" and not route.query:
            self._owner()
            bd = s.get_custom_backdrop()
            if bd is None:
                raise NotFound
            self.send_response(200)
            self._headers(bd["media_type"], len(bd["data"]))
            self.wfile.write(bd["data"])
            return None
        if route.path == "/owner/library/summary" and not route.query:
            self._owner()
            return s.library_summary()
        if route.path == "/owner/system/health" and not route.query:
            self._owner()
            aid = s.get_archive_id()
            snaps = list_snapshots(self.server.db_path, archive_id=aid)
            health = s.system_health()
            health["backups"] = {
                "count": len(snaps),
                "latest_id": snaps[0].get("id") if snaps else None,
                "latest_created_at": snaps[0].get("created_at") if snaps else None,
            }
            health["desktop"] = self._desktop_info(include_paths=False)
            return health
        if route.path == "/owner/state" and not route.query:
            self._owner()
            return self._state()
        if route.path == "/owner/desktop/info" and not route.query:
            self._owner()
            return self._desktop_info(include_paths=True)
        if route.path == "/owner/snapshots/verify":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=2)
            if any(k != "id" or len(v) != 1 for k, v in query.items()) or "id" not in query:
                raise BadRequest("invalid query")
            snap_id = query["id"][0]
            aid = s.get_archive_id()
            report = verify_snapshot(self.server.db_path, snap_id, expected_archive_id=aid)
            s.record_security_event("snapshot.verify", outcome="ok" if report.get("ok") else "failed")
            return report
        if route.path == "/owner/threads" and not route.query:
            self._owner()
            return {"threads": s.list_threads()}
        if route.path == "/owner/thread":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=True, max_num_fields=10)
            allowed_keys = {
                "thread_key",
                "source_name",
                "source_type",
                "source_channel",
                "source_conversation_ref",
                "offset",
                "limit",
                "q",
                "jump_to_bookmark",
            }
            if any(k not in allowed_keys or len(v) != 1 for k, v in query.items()) or "thread_key" not in query:
                raise BadRequest("invalid query")
            offset = int(query["offset"][0]) if "offset" in query and query["offset"][0] != "" else 0
            limit = int(query["limit"][0]) if "limit" in query and query["limit"][0] != "" else None
            jtb_raw = query.get("jump_to_bookmark", ["0"])[0].lower()
            if jtb_raw not in ("0", "1", "true", "false", ""):
                raise BadRequest("invalid jump_to_bookmark")
            return s.list_thread_records(
                query["thread_key"][0],
                source_name=query["source_name"][0] if "source_name" in query else None,
                source_type=query["source_type"][0] if "source_type" in query else None,
                source_channel=query["source_channel"][0] if "source_channel" in query else None,
                source_conversation_ref=(
                    query["source_conversation_ref"][0]
                    if "source_conversation_ref" in query
                    else None
                ),
                offset=offset,
                limit=limit,
                query=query.get("q", [""])[0],
                jump_to_bookmark=jtb_raw in ("1", "true"),
            )
        if route.path == "/owner/records/revisions":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=2)
            if any(k != "record_id" or len(v) != 1 for k, v in query.items()) or "record_id" not in query:
                raise BadRequest("invalid query")
            return s.get_record_revisions(query["record_id"][0])
        if route.path == "/owner/privacy/overview" and not route.query:
            self._owner()
            return s.privacy_overview()
        if route.path == "/owner/privacy/rules" and not route.query:
            self._owner()
            return {"rules": s.list_privacy_rules()}
        if route.path == "/owner/privacy/overrides":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=2)
            if any(k != "record_id" or len(v) != 1 for k, v in query.items()):
                raise BadRequest("invalid query")
            rid = query.get("record_id", [None])[0]
            return {"overrides": s.list_record_privacy_overrides(record_id=rid)}
        if route.path == "/owner/privacy/presets" and not route.query:
            self._owner()
            return {"presets": s.list_permission_presets()}
        if route.path == "/owner/privacy/batch-ops":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=2)
            if any(k != "limit" or len(v) != 1 for k, v in query.items()):
                raise BadRequest("invalid query")
            limit = int(query.get("limit", ["20"])[0])
            return {"ops": s.list_batch_privacy_ops(limit=limit)}
        if route.path == "/owner/web-sync/preview" and not route.query:
            self._owner()
            return s.preview_web_sync()
        if route.path == "/owner/ui/preferences" and not route.query:
            self._owner()
            return s.get_ui_preferences()
        if route.path == "/owner/snapshots/restore-command":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=2)
            if any(k != "id" or len(v) != 1 for k, v in query.items()) or "id" not in query:
                raise BadRequest("invalid query")
            snap_id = query["id"][0]
            aid = s.get_archive_id()
            snaps = list_snapshots(self.server.db_path, archive_id=aid)
            if not any(item.get("id") == snap_id for item in snaps):
                raise NotFound
            db_abs = str(self.server.db_path.resolve())
            launch = _runtime_launch_info()
            snap_script = str((Path(__file__).resolve().parent / "snapshot.py").resolve())
            cmd_installed = (
                f"recallleaf-snapshot restore {_quote_cli_arg(snap_id)} "
                f"--data {_quote_cli_arg(db_abs)} --archive-id {_quote_cli_arg(aid)} --yes"
            )
            cmd_source = (
                f"{_quote_cli_arg(sys.executable)} {_quote_cli_arg(snap_script)} "
                f"restore {_quote_cli_arg(snap_id)} "
                f"--data {_quote_cli_arg(db_abs)} --archive-id {_quote_cli_arg(aid)} --yes"
            )
            try:
                uses_default_db = self.server.db_path.resolve() == default_database().resolve()
            except OSError:
                uses_default_db = False
            s.record_security_event("snapshot.restore_cmd", outcome="ok")
            return {
                "id": snap_id,
                "archive_id": aid,
                "data_path": db_abs,
                "uses_default_db": uses_default_db,
                "command": cmd_source if launch["install_mode"] == "source" else cmd_installed,
                "command_installed": cmd_installed,
                "command_source": cmd_source,
                "offline_required": True,
                "steps": [
                    "第 1 步：切回启动续页的终端窗口，输入 q 后按回车（或按 Ctrl+C）先关闭本机服务与云端网关。",
                    (
                        "第 2 步：打开程序文件夹，双击 Restore-RecallLeaf.cmd，确认目标档案路径，选择这个快照并按提示确认恢复。也可在 Windows 命令提示符（CMD，不是 PowerShell）粘贴下方命令。恢复前会留存回退前备份。"
                        if os.name == "nt" and launch["install_mode"] == "source"
                        else "第 2 步：在 Windows 命令提示符（CMD），或 macOS/Linux 终端粘贴下方恢复命令并执行；恢复前会自动留存回退前备份。"
                    ),
                    "第 3 步：看到恢复成功提示后，重新双击 Start-RecallLeaf.cmd（或运行 start-recallleaf.sh）打开续页。出于安全考虑，旧 AI 助手令牌与授权均需重新开启。",
                ],
                "warning": (
                    "请先停止所有本机服务与云端网关后再执行；恢复仅作用于当前档案库，"
                    "且所有 Agent 令牌与授权将保持撤销状态，不会复活。"
                ),
            }
        if route.path == "/owner/brief-preview":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=3)
            if any(k not in ("agent_id", "max_chars") or len(v) != 1 for k, v in query.items()):
                raise BadRequest("invalid query")
            agent_id = query.get("agent_id", [None])[0]
            if not agent_id:
                raise BadRequest("agent_id required")
            max_chars = int(query.get("max_chars", [str(DEFAULT_BRIEF_MAX_CHARS)])[0])
            return s.preview_agent_brief(agent_id, max_chars=max_chars)
        if route.path == "/owner/search-preview":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=True, max_num_fields=4)
            if any(
                k not in ("agent_id", "q", "limit", "brief_slot") or len(v) != 1
                for k, v in query.items()
            ):
                raise BadRequest("invalid query")
            agent_id = query.get("agent_id", [None])[0]
            if not agent_id:
                raise BadRequest("agent_id required")
            q = query.get("q", [""])[0]
            limit = int(query.get("limit", ["20"])[0])
            brief_slot = query.get("brief_slot", [None])[0]
            return s.preview_agent_search(agent_id, q, limit, brief_slot=brief_slot)
        if route.path == "/owner/notes/revisions":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=2)
            if any(k != "note_id" or len(v) != 1 for k, v in query.items()) or "note_id" not in query:
                raise BadRequest("invalid query")
            return {"revisions": s.get_note_revisions(query["note_id"][0])}
        if route.path == "/owner/export":
            self._owner()
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=4)
            if any(k not in ("tag", "kind", "download") or len(v) != 1 for k, v in query.items()):
                raise BadRequest("invalid query")
            tag = query.get("tag", [None])[0]
            kind = query.get("kind", [None])[0]
            exported = s.export_records(tag=tag, kind=kind)
            if query.get("download", ["0"])[0] == "1":
                payload = json.dumps(exported, ensure_ascii=False, indent=2).encode("utf-8")
                self.send_response(200)
                self._headers("application/json; charset=utf-8", len(payload), "recallleaf-export-v1.json")
                self.wfile.write(payload)
                return None
            return exported
        if route.path == "/mcp":
            self._respond(405, {"error": "method not allowed"}, extra_headers={"Allow": "POST"})
            return None
        if route.path == "/v1/memory/brief":
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            query = parse_qs(route.query, keep_blank_values=False, max_num_fields=4)
            if any(
                k not in ("max_items", "max_chars", "include_notes") or len(v) != 1
                for k, v in query.items()
            ):
                raise BadRequest("invalid query")
            max_items = int(query.get("max_items", ["5"])[0])
            max_chars = int(query.get("max_chars", [str(DEFAULT_BRIEF_MAX_CHARS)])[0])
            inc_raw = query.get("include_notes", ["1"])[0].lower()
            if inc_raw not in ("0", "1", "true", "false"):
                raise BadRequest("invalid include_notes")
            include_notes = inc_raw in ("1", "true")
            return s.startup_brief(
                token,
                max_items_per_section=max_items,
                max_chars=max_chars,
                include_notes=include_notes,
            )
        if route.path == "/v1/memory/search":
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            query = parse_qs(route.query, keep_blank_values=True, max_num_fields=4)
            if any(
                key not in ("q", "limit", "brief_slot") or len(values) != 1
                for key, values in query.items()
            ):
                raise BadRequest("invalid query")
            q = query.get("q", [""])[0]
            limit = int(query.get("limit", ["20"])[0])
            brief_slot = query.get("brief_slot", [None])[0]
            return {
                "results": [
                    _format_agent_item(value)
                    for value in s.search(token, q, limit, brief_slot=brief_slot)
                ]
            }
        m = re.fullmatch(r"/v1/memory/item/([a-zA-Z0-9_-]{1,100})", route.path)
        if m and not route.query:
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            value = s.read(token, m.group(1))
            if value is None:
                raise NotFound
            return _format_agent_item(value)
        if route.path == "/v1/notes":
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            query = parse_qs(route.query, keep_blank_values=True, max_num_fields=5)
            if any(
                k not in ("scope", "note_type", "q", "limit") or len(v) != 1
                for k, v in query.items()
            ):
                raise BadRequest("invalid query")
            scope = query.get("scope", ["all"])[0]
            note_type = query.get("note_type", [None])[0] or None
            q = query.get("q", [""])[0]
            limit = int(query.get("limit", ["20"])[0])
            return {
                "notes": s.agent_list_notes(
                    token,
                    scope=scope,
                    note_type=note_type,
                    query=q,
                    limit=limit,
                    via_remote=False,
                    via_mcp=False,
                )
            }
        m_note = re.fullmatch(r"/v1/notes/item/([a-zA-Z0-9_-]{1,100})", route.path)
        if m_note and not route.query:
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            value = s.agent_read_note(token, m_note.group(1), via_remote=False, via_mcp=False)
            if value is None:
                raise NotFound
            return value
        raise NotFound

    @staticmethod
    def _import_payload(b):
        encoded = _string(b, "data_b64")
        if len(encoded) > ((MAX_IMPORT_BYTES + 2) // 3) * 4:
            raise BadRequest("import exceeds limit")
        try:
            data = base64.b64decode(encoded, validate=True)
        except binascii.Error:
            raise BadRequest("invalid import")
        return prepare_import(_string(b, "filename"), data, _string(b, "mode"))

    def _post(self, route):
        if route.query:
            raise NotFound
        s = self.server.store
        if route.path == "/desktop/wake":
            hooks = getattr(self.server, "desktop_hooks", None) or {}
            verify_fn = hooks.get("verify_wake")
            wake_fn = hooks.get("wake")
            if not callable(verify_fn) or not callable(wake_fn):
                raise NotFound
            if not verify_fn(self.headers.get("X-RecallLeaf-Wake")):
                s.record_security_event("desktop.wake", outcome="denied")
                raise PermissionError("invalid desktop wake token")
            b = self._body()
            raw_files = b.get("import_files")
            if raw_files is not None and (
                not isinstance(raw_files, list)
                or len(raw_files) > 12
                or any(not isinstance(item, str) for item in raw_files)
            ):
                raise BadRequest("invalid import_files")
            return wake_fn(import_files=raw_files or [])
        if route.path == "/owner/session/redeem":
            b = self._body()
            ticket = _string(b, "ticket")
            token = self.server.redeem_launch_ticket(ticket)
            if token is None:
                s.record_security_event("owner.session.redeem", outcome="denied")
                raise PermissionError("invalid or expired launch ticket")
            s.record_security_event("owner.session.redeem", outcome="ok")
            return {"owner_token": token}
        if route.path == "/mcp":
            try:
                token = self._agent()
            except PermissionError:
                s.record_security_event("agent.mcp", outcome="missing_bearer")
                raise
            self._enforce_agent_rate_limit(token)
            if s.get_kill_switch()["paused"]:
                s.record_security_event("agent.mcp", outcome="paused")
                raise PermissionError("agent access paused")
            if s.authenticate_agent_policy(token) is None:
                s.record_security_event("agent.mcp", outcome="denied")
                raise PermissionError("authorization required")
            b = self._body()
            status, resp_obj, extra = handle_mcp_http_request(
                s,
                token,
                b,
                protocol_header=self.headers.get("Mcp-Protocol-Version"),
                via_remote=False,
            )
            self._respond(status, resp_obj, extra_headers=extra)
            return None
        if route.path == "/v1/memory/import":
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            s.check_import_permission(token)
            b = self._body()
            idem = _optional_string(b, "idempotency_key")
            return {
                "imported": s.agent_import_records(
                    token, self._import_payload(b), idempotency_key=idem
                )
            }
        if route.path == "/v1/notes":
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            b = self._body()
            rel = b.get("related_grant_ids", [])
            return s.agent_write_note(
                token,
                _string(b, "note_type"),
                _string(b, "title"),
                _string(b, "body"),
                tags=_tags(b),
                related_grant_ids=rel,
                idempotency_key=_optional_string(b, "idempotency_key"),
            )
        if route.path == "/v1/notes/edit":
            token = self._agent()
            self._enforce_agent_rate_limit(token)
            b = self._body()
            return s.agent_edit_note(
                token,
                _string(b, "id"),
                expected_version=_version(b, "expected_version"),
                title=_string(b, "title") if "title" in b else _UNSET,
                body=_string(b, "body") if "body" in b else _UNSET,
                note_type=_string(b, "note_type") if "note_type" in b else _UNSET,
                tags=_tags(b) if "tags" in b else _UNSET,
                status=_string(b, "status") if "status" in b else _UNSET,
            )

        self._owner()
        b = self._body()
        match route.path:
            case "/owner/import":
                return {"records": s.import_records(self._import_payload(b))}
            case "/owner/demo/load":
                return _load_fictional_demo_archive(s)
            case "/owner/demo/clear":
                return _clear_fictional_demo_archive(s)
            case "/owner/records":
                cont = b.get("continuity")
                ev = b.get("evidence")
                if cont is not None and not isinstance(cont, dict):
                    raise BadRequest("continuity must be an object")
                if ev is not None and not isinstance(ev, dict):
                    raise BadRequest("evidence must be an object")
                parts = b.get("participants")
                if parts is not None and not isinstance(parts, (list, str)):
                    raise BadRequest("participants must be a list or text")
                return s.create(
                    _string(b, "title"),
                    _string(b, "body", ""),
                    _tags(b),
                    occurred_at=_optional_string(b, "occurred_at"),
                    record_kind=_string(b, "record_kind", "fact"),
                    continuity=cont,
                    evidence=ev,
                    source_folder=_optional_string(b, "source_folder")
                    or _optional_string(b, "folder")
                    or "",
                    participants=parts,
                    source_reliability=_string(b, "source_reliability", "original"),
                    supersedes_record_id=_optional_string(b, "supersedes_record_id"),
                    correction_note=_string(b, "correction_note", ""),
                )
            case "/owner/records/update":
                kwargs = {"expected_version": _version(b)}
                if "occurred_at" in b:
                    kwargs["occurred_at"] = _optional_string(b, "occurred_at")
                if "record_kind" in b:
                    kwargs["record_kind"] = _string(b, "record_kind")
                if "continuity" in b:
                    if b["continuity"] is not None and not isinstance(b["continuity"], dict):
                        raise BadRequest("continuity must be an object or null")
                    kwargs["continuity"] = b["continuity"]
                if "evidence" in b:
                    if b["evidence"] is not None and not isinstance(b["evidence"], dict):
                        raise BadRequest("evidence must be an object or null")
                    kwargs["evidence"] = b["evidence"]
                if "source_folder" in b or "folder" in b:
                    kwargs["source_folder"] = (
                        _optional_string(b, "source_folder")
                        or _optional_string(b, "folder")
                        or ""
                    )
                if "participants" in b:
                    kwargs["participants"] = b["participants"]
                if "source_reliability" in b:
                    kwargs["source_reliability"] = _string(b, "source_reliability")
                if "edit_reason" in b or "change_summary" in b:
                    kwargs["edit_reason"] = _string(
                        b,
                        "edit_reason",
                        _string(b, "change_summary", ""),
                    )
                if "correction_note" in b:
                    kwargs["correction_note"] = _string(b, "correction_note", "")
                return s.update(
                    _string(b, "id"),
                    _string(b, "title"),
                    _string(b, "body", ""),
                    _tags(b),
                    **kwargs,
                )
            case "/owner/records/confirm-attribution":
                parts = b.get("participants")
                if parts is not None and not isinstance(parts, (list, str)):
                    raise BadRequest("participants must be a list or text")
                return s.confirm_record_attribution(
                    _string(b, "id"),
                    source_actor_alias=_optional_string(b, "source_actor_alias"),
                    participants=parts,
                    source_reliability=_string(b, "source_reliability", "original"),
                )
            case "/owner/records/review":
                return s.review_record(_string(b, "id"), _string(b, "status", "confirmed"))
            case "/owner/records/review-batch":
                status = _string(b, "status", "confirmed")
                all_pending = b.get("all_pending", False)
                if type(all_pending) is not bool:
                    raise BadRequest("all_pending must be a boolean")
                record_ids = b.get("record_ids")
                import_batch_id = _optional_string(b, "import_batch_id")
                expected_versions = b.get("expected_versions")
                if expected_versions is not None and not isinstance(expected_versions, dict):
                    raise BadRequest("expected_versions must be an object")
                return s.review_records_batch(
                    record_ids=record_ids,
                    import_batch_id=import_batch_id,
                    all_pending=all_pending,
                    status=status,
                    expected_versions=expected_versions,
                )
            case "/owner/evidence/verify":
                rid = _optional_string(b, "record_id") or _optional_string(b, "id")
                if not rid:
                    raise BadRequest("record_id required")
                return s.verify_evidence(rid)
            case "/owner/evidence/pin":
                rid = _optional_string(b, "record_id") or _optional_string(b, "id")
                if not rid:
                    raise BadRequest("record_id required")
                return s.pin_evidence_version(rid)
            case "/owner/threads/bookmark":
                return s.set_thread_bookmark(
                    _string(b, "thread_key"),
                    _string(b, "last_record_id"),
                    source_name=_string(b, "source_name", ""),
                    source_type=_string(b, "source_type", ""),
                    source_channel=_string(b, "source_channel", ""),
                    source_conversation_ref=_string(b, "source_conversation_ref", ""),
                )
            case "/owner/records/delete":
                s.delete(_string(b, "id"))
            case "/owner/imports/delete-batch":
                deleted = s.delete_import_batch(_string(b, "batch_id"))
                return {"deleted": deleted}
            case "/owner/snapshots/create":
                note = _string(b, "note", "")
                snap = create_snapshot(
                    self.server.db_path,
                    reason="manual",
                    note=note,
                    app_version=__version__,
                    archive_id=s.get_archive_id(),
                )
                s.record_snapshot_event("snapshot.create", outcome="ok")
                return snap
            case "/owner/snapshots/verify":
                snap_id = _string(b, "id")
                res = verify_snapshot(
                    self.server.db_path, snap_id, expected_archive_id=s.get_archive_id()
                )
                s.record_snapshot_event(
                    "snapshot.verify", outcome="ok" if res.get("ok") else "mismatch"
                )
                return res
            case "/owner/agents":
                rpm = b.get("max_requests_per_min", DEFAULT_RATE_LIMIT)
                if type(rpm) is not int:
                    raise BadRequest("max_requests_per_min must be an integer")
                allowed_ch = b.get("allowed_channels")
                if allowed_ch is not None and not isinstance(allowed_ch, list):
                    raise BadRequest("allowed_channels must be a list")
                return s.create_agent(
                    _string(b, "name"),
                    trust_zone=_string(b, "trust_zone", "local_stdio"),
                    purpose=_string(b, "purpose", ""),
                    max_requests_per_min=rpm,
                    model_name=_string(b, "model_name", ""),
                    device_name=_string(b, "device_name", ""),
                    allowed_channels=allowed_ch,
                    preset_id=_optional_string(b, "preset_id"),
                )
            case "/owner/agents/policy":
                kwargs = {}
                if "trust_zone" in b:
                    kwargs["trust_zone"] = _string(b, "trust_zone")
                if "purpose" in b:
                    kwargs["purpose"] = _string(b, "purpose")
                if "max_requests_per_min" in b:
                    if type(b["max_requests_per_min"]) is not int:
                        raise BadRequest("max_requests_per_min must be an integer")
                    kwargs["max_requests_per_min"] = b["max_requests_per_min"]
                if "allow_remote_import" in b:
                    if type(b["allow_remote_import"]) is not bool:
                        raise BadRequest("allow_remote_import must be a boolean")
                    kwargs["allow_remote_import"] = b["allow_remote_import"]
                if "allow_remote_notes" in b:
                    if type(b["allow_remote_notes"]) is not bool:
                        raise BadRequest("allow_remote_notes must be a boolean")
                    kwargs["allow_remote_notes"] = b["allow_remote_notes"]
                if "model_name" in b:
                    kwargs["model_name"] = _string(b, "model_name")
                if "device_name" in b:
                    kwargs["device_name"] = _string(b, "device_name")
                if "allowed_channels" in b:
                    if not isinstance(b["allowed_channels"], list):
                        raise BadRequest("allowed_channels must be a list")
                    kwargs["allowed_channels"] = b["allowed_channels"]
                if "preset_id" in b:
                    kwargs["preset_id"] = _optional_string(b, "preset_id")
                if not s.update_agent_policy(_string(b, "id"), **kwargs):
                    raise NotFound
            case "/owner/agents/import-permission":
                allowed = b.get("allowed")
                if type(allowed) is not bool:
                    raise BadRequest("allowed must be a boolean")
                if not s.set_import_permission(_string(b, "id"), allowed):
                    raise NotFound
            case "/owner/agents/notes-permission":
                allowed = b.get("allowed")
                if type(allowed) is not bool:
                    raise BadRequest("allowed must be a boolean")
                if not s.set_notes_permission(_string(b, "id"), allowed):
                    raise NotFound
            case "/owner/agents/scoped-token":
                ttl = b.get("ttl_minutes", 120)
                if type(ttl) is not int:
                    raise BadRequest("ttl_minutes must be an integer")
                scopes = b.get("scopes", ["brief", "read"])
                if not isinstance(scopes, list):
                    raise BadRequest("scopes must be a list")
                return s.create_scoped_token(
                    _string(b, "agent_id"),
                    scopes=scopes,
                    ttl_minutes=ttl,
                    label=_string(b, "label", ""),
                )
            case "/owner/agents/scoped-token/revoke":
                if not s.revoke_scoped_token(_string(b, "id")):
                    raise NotFound
            case "/owner/agents/revoke":
                s.revoke_agent(_string(b, "id"))
            case "/owner/grants":
                share_bucket = b.get("share_time_bucket", False)
                if type(share_bucket) is not bool:
                    raise BadRequest("share_time_bucket must be a boolean")
                prio = b.get("brief_priority", 0)
                if type(prio) is not int:
                    raise BadRequest("brief_priority must be an integer")
                return {
                    "id": s.grant(
                        _string(b, "agent_id"),
                        _string(b, "record_id"),
                        _string(b, "excerpt"),
                        expected_version=_version(b),
                        expires_at=_optional_string(b, "expires_at"),
                        purpose=_string(b, "purpose", ""),
                        citation_label=_optional_string(b, "citation_label"),
                        share_time_bucket=share_bucket,
                        brief_slot=_string(b, "brief_slot", ""),
                        brief_priority=prio,
                    )
                }
            case "/owner/grants/revoke":
                s.revoke_grant(_string(b, "id"))
            case "/owner/privacy/filter":
                crit = b.get("criteria")
                if crit is not None and not isinstance(crit, dict):
                    raise BadRequest("criteria must be an object")
                limit = b.get("limit", 500)
                if type(limit) is not int:
                    raise BadRequest("limit must be an integer")
                return s.filter_records(criteria=crit, limit=limit)
            case "/owner/privacy/batch/preview":
                return s.preview_batch_privacy(
                    action=_string(b, "action"),
                    agent_id=_optional_string(b, "agent_id"),
                    record_ids=b.get("record_ids"),
                    criteria=b.get("criteria"),
                    channels=b.get("channels"),
                    brief_slot=_string(b, "brief_slot", ""),
                    excerpt_mode=_string(b, "excerpt_mode", "summary_auto"),
                    excerpt_template=_string(b, "excerpt_template", ""),
                    purpose=_string(b, "purpose", ""),
                    expires_at=_optional_string(b, "expires_at"),
                    override_mode=_optional_string(b, "override_mode"),
                    reason=_string(b, "reason", ""),
                )
            case "/owner/privacy/batch/apply":
                return s.apply_batch_privacy(
                    action=_string(b, "action"),
                    agent_id=_optional_string(b, "agent_id"),
                    record_ids=b.get("record_ids"),
                    criteria=b.get("criteria"),
                    channels=b.get("channels"),
                    brief_slot=_string(b, "brief_slot", ""),
                    excerpt_mode=_string(b, "excerpt_mode", "summary_auto"),
                    excerpt_template=_string(b, "excerpt_template", ""),
                    purpose=_string(b, "purpose", ""),
                    expires_at=_optional_string(b, "expires_at"),
                    override_mode=_optional_string(b, "override_mode"),
                    reason=_string(b, "reason", ""),
                )
            case "/owner/privacy/batch/undo":
                return s.undo_last_batch_privacy(op_id=_optional_string(b, "op_id"))
            case "/owner/privacy/rules":
                auto_future = b.get("auto_apply_future", True)
                enabled = b.get("enabled", True)
                retroactive = b.get("retroactive", False)
                priority = b.get("priority", 0)
                if (
                    type(auto_future) is not bool
                    or type(enabled) is not bool
                    or type(retroactive) is not bool
                    or type(priority) is not int
                ):
                    raise BadRequest("invalid rule flags")
                return s.create_privacy_rule(
                    _string(b, "name"),
                    effect=_string(b, "effect", "allow"),
                    criteria=b.get("criteria"),
                    agent_id=_optional_string(b, "agent_id"),
                    model_name=_string(b, "model_name", ""),
                    device_name=_string(b, "device_name", ""),
                    purpose=_string(b, "purpose", ""),
                    channels=b.get("channels"),
                    brief_slot=_string(b, "brief_slot", ""),
                    excerpt_mode=_string(b, "excerpt_mode", "summary_auto"),
                    excerpt_template=_string(b, "excerpt_template", ""),
                    auto_apply_future=auto_future,
                    enabled=enabled,
                    priority=priority,
                    retroactive=retroactive,
                )
            case "/owner/privacy/rules/update":
                kwargs = {}
                if "name" in b:
                    kwargs["name"] = _string(b, "name")
                if "enabled" in b:
                    kwargs["enabled"] = b["enabled"]
                if "auto_apply_future" in b:
                    kwargs["auto_apply_future"] = b["auto_apply_future"]
                if "channels" in b:
                    kwargs["channels"] = b["channels"]
                if "criteria" in b:
                    kwargs["criteria"] = b["criteria"]
                if "brief_slot" in b:
                    kwargs["brief_slot"] = _string(b, "brief_slot")
                if "priority" in b:
                    kwargs["priority"] = b["priority"]
                return s.update_privacy_rule(_string(b, "id"), **kwargs)
            case "/owner/privacy/rules/delete":
                if not s.delete_privacy_rule(_string(b, "id")):
                    raise NotFound
            case "/owner/privacy/overrides":
                return s.set_record_privacy_override(
                    _string(b, "record_id"),
                    _string(b, "override_mode"),
                    agent_id=_optional_string(b, "agent_id"),
                    channel=_string(b, "channel", ""),
                    reason=_string(b, "reason", ""),
                )
            case "/owner/privacy/overrides/clear":
                if not s.clear_record_privacy_override(_string(b, "id")):
                    raise NotFound
            case "/owner/privacy/presets":
                can_import = b.get("can_import", False)
                can_write_notes = b.get("can_write_notes", False)
                if type(can_import) is not bool or type(can_write_notes) is not bool:
                    raise BadRequest("boolean flags required")
                return s.create_permission_preset(
                    _string(b, "name"),
                    description=_string(b, "description", ""),
                    channels=b.get("channels"),
                    scopes=b.get("scopes", ["brief", "read"]),
                    brief_slot=_string(b, "brief_slot", ""),
                    excerpt_mode=_string(b, "excerpt_mode", "summary_auto"),
                    can_import=can_import,
                    can_write_notes=can_write_notes,
                    trust_zone=_string(b, "trust_zone", "local_stdio"),
                )
            case "/owner/privacy/presets/delete":
                if not s.delete_permission_preset(_string(b, "id")):
                    raise NotFound
            case "/owner/web-sync/config":
                enabled = b.get("enabled")
                if type(enabled) is not bool:
                    raise BadRequest("enabled must be a boolean")
                export_dir = _optional_string(b, "export_dir")
                if enabled and not export_dir and not s.get_web_sync_config().get("export_dir"):
                    export_dir = str(self.server.db_path.parent / "web_sync_export")
                return s.set_web_sync_config(
                    enabled=enabled,
                    export_dir=export_dir,
                )
            case "/owner/web-sync/export":
                export_dir = _optional_string(b, "export_dir")
                if not export_dir and not s.get_web_sync_config().get("export_dir"):
                    export_dir = str(self.server.db_path.parent / "web_sync_export")
                try:
                    return s.run_web_sync_export(export_dir=export_dir)
                except PermissionError as exc:
                    msg = str(exc)
                    code = "kill_switch_paused" if "kill switch" in msg else "web_sync_disabled"
                    self._respond(409, {"error": code})
                    return None
            case "/owner/web-sync/purge":
                export_dir = _optional_string(b, "export_dir")
                if not export_dir and not s.get_web_sync_config().get("export_dir"):
                    export_dir = str(self.server.db_path.parent / "web_sync_export")
                return s.purge_web_sync(export_dir=export_dir)
            case "/owner/ui/preferences":
                return s.set_ui_preferences(
                    theme=_optional_string(b, "theme"),
                    onboarding_dismissed=b.get("onboarding_dismissed"),
                    close_behavior=_optional_string(b, "close_behavior"),
                    reader_font_size=_optional_string(b, "reader_font_size"),
                    hero_scene=_optional_string(b, "hero_scene"),
                    reading_bookmarks=b.get("reading_bookmarks"),
                )
            case "/owner/ui/backdrop":
                filename = _optional_string(b, "filename") or "backdrop"
                raw_b64 = _string(b, "data_b64")
                try:
                    raw_bytes = base64.b64decode(raw_b64.encode("ascii"), validate=True)
                except Exception as exc:
                    raise BadRequest("invalid base64 image data") from exc
                meta = s.set_custom_backdrop(filename, raw_bytes)
                return {"ok": True, "custom_backdrop": meta, "preferences": s.get_ui_preferences()}
            case "/owner/ui/backdrop/clear":
                prefs = s.clear_custom_backdrop()
                return {"ok": True, "preferences": prefs}
            case "/owner/desktop/action":
                act = _string(b, "action")
                hooks = getattr(self.server, "desktop_hooks", None) or {}
                if act == "consume_staged_imports":
                    fn = hooks.get("consume_staged_imports")
                    return {"files": fn() if callable(fn) else []}
                if act == "open_data_folder" and not callable(hooks.get("action")):
                    from .desktop import open_folder_in_file_manager

                    data_dir = self.server.db_path.resolve().parent
                    return {
                        "ok": True,
                        "action": "open_data_folder",
                        "opened": open_folder_in_file_manager(data_dir),
                        "data_dir": str(data_dir),
                    }
                action_fn = hooks.get("action")
                if not callable(action_fn):
                    raise BadRequest("desktop shell not active")
                return action_fn(act, b)
            case "/owner/agents/handoff-grants":
                dry_run = b.get("dry_run", False)
                if type(dry_run) is not bool:
                    raise BadRequest("dry_run must be a boolean")
                include_notes = b.get("include_notes", False)
                if type(include_notes) is not bool:
                    raise BadRequest("include_notes must be a boolean")
                rec_ids = b.get("record_ids")
                if rec_ids is not None and (
                    not isinstance(rec_ids, list)
                    or any(not isinstance(r, str) for r in rec_ids)
                ):
                    raise BadRequest("invalid record_ids")
                return s.handoff_agent_grants(
                    _string(b, "source_agent_id"),
                    _string(b, "target_agent_id"),
                    record_ids=rec_ids,
                    include_notes=include_notes,
                    dry_run=dry_run,
                    preview_id=b.get("preview_id"),
                )
            case "/owner/notes/delete":
                s.delete_note(_string(b, "id"))
            case "/owner/notes/status":
                return s.set_note_status(_string(b, "id"), _string(b, "status"))
            case "/owner/note-grants":
                inc_brief = b.get("include_in_brief", False)
                share_author = b.get("share_author_label", True)
                if type(inc_brief) is not bool or type(share_author) is not bool:
                    raise BadRequest("boolean flags required")
                return {
                    "id": s.grant_note(
                        _string(b, "reader_agent_id"),
                        _string(b, "note_id"),
                        _string(b, "excerpt"),
                        expected_version=_version(b, "note_version"),
                        expires_at=_optional_string(b, "expires_at"),
                        include_in_brief=inc_brief,
                        share_author_label=share_author,
                    )
                }
            case "/owner/note-grants/revoke":
                s.revoke_note_grant(_string(b, "id"))
            case "/owner/privacy/scan":
                return scan_outbound_text(_string(b, "text", ""))
            case "/owner/kill-switch":
                paused = b.get("paused")
                if type(paused) is not bool:
                    raise BadRequest("paused must be a boolean")
                return s.set_kill_switch(paused)
            case "/owner/audit/purge":
                keep_latest = b.get("keep_latest", 0)
                if type(keep_latest) is not int:
                    raise BadRequest("keep_latest must be an integer")
                return {"removed": s.purge_audit(keep_latest=keep_latest)}
            case _:
                raise NotFound
        return {"ok": True}

    def _dispatch(self, method):
        route_path = ""
        try:
            self._validate_boundary()
            route = urlsplit(self.path)
            route_path = route.path
            with self.server.store_lock:
                if method == "GET":
                    result = self._get(route)
                else:
                    result = self._post(route)
            if result is not None:
                self._respond(200, result)
        except NotFound:
            self._respond(404, {"error": "not found"})
        except PermissionError:
            self._respond(403, {"error": "access denied"})
        except TooManyRequests:
            self._respond(429, {"error": "rate limit exceeded"})
        except KeyError:
            self._respond(404, {"error": "not found"})
        except IdempotencyConflictError:
            self._respond(409, {"error": "idempotency key conflict"})
        except SourceConflictError as exc:
            if route_path.startswith("/owner/"):
                self._respond(
                    409,
                    {
                        "error": "source conflict",
                        "conflict_type": exc.conflict_type,
                        "details": exc.details,
                    },
                )
            else:
                self._respond(409, {"error": "import conflict"})
        except (BadRequest, ValueError, UnicodeError, OverflowError, TimeoutError):
            self._respond(400, {"error": "invalid request"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self._respond(500, {"error": "local service error"})

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._respond(405, {"error": "method not allowed"})

    def do_OPTIONS(self):
        self._respond(405, {"error": "method not allowed"})


def default_database(*, env=None, home: Path | None = None, platform_name: str | None = None) -> Path:
    environ = os.environ if env is None else env
    plat = os.name if platform_name is None else platform_name
    override = environ.get("RECALLLEAF_DATA_PATH", "").strip()
    if override:
        return Path(override)
    base_home = Path.home() if home is None else Path(home)
    if plat == "nt":
        local_app_data = environ.get("LOCALAPPDATA", "").strip()
        root = Path(local_app_data) if local_app_data else base_home / "AppData" / "Local"
    else:
        xdg = environ.get("XDG_DATA_HOME", "").strip()
        root = Path(xdg) if xdg else base_home / ".local" / "share"
    brand_path = root / "RecallLeaf" / "memory.sqlite3"
    legacy_path = root / "MnemosynePublic" / "memory.sqlite3"
    # Seamless compatibility with existing 0.1.x local instances without migrating or resetting data.
    if legacy_path.exists() and not brand_path.exists():
        return legacy_path
    return brand_path


def _start_console_reopen_listener(server: MemoryHTTPServer):
    """Allow interactive users to reopen the owner tab ('o'), inspect status ('s'), or stop ('q')."""
    def _watch():
        try:
            for line in sys.stdin:
                cmd = line.strip().lower()
                if cmd in ("o", "open"):
                    if webbrowser.open(server.launch_url(desktop=False)):
                        print("已重新打开本机管理页 / Reopened owner console in default browser.", flush=True)
                    else:
                        print("未能自动唤起默认浏览器，请检查系统默认浏览器设置。", flush=True)
                elif cmd in ("s", "status"):
                    with server.store_lock:
                        ov = server.store.privacy_overview()
                    sm = ov.get("summary") or {}
                    paused_txt = "已开启全局紧急熔断" if sm.get("kill_switch_paused") else "正常运行"
                    print(
                        f"状态：{paused_txt} ｜ 地址：{server.base_url} ｜ 数据文件：{server.db_path}\n"
                        f"统计：记录 {sm.get('total_records', 0)} 条（受保护 {sm.get('protected_records', 0)} 条）"
                        f" · 有效助手 {sm.get('active_agents', 0)} 位 · 活动授权 {sm.get('active_grants', 0)} 条",
                        flush=True,
                    )
                elif cmd in ("h", "help", "?"):
                    print(
                        "本机控制台快捷键（输入单个字母后按回车）：\n"
                        "  o  — 误关或误刷浏览器后，免重启重新打开管理页\n"
                        "  s  — 查看当前服务地址、数据文件位置与记录/授权概览（不打印令牌）\n"
                        "  q  — 安全停止本机服务（等同于按 Ctrl+C）",
                        flush=True,
                    )
                elif cmd in ("q", "quit"):
                    server.shutdown()
                    return
        except (OSError, ValueError):
            return

    Thread(target=_watch, name="recallleaf-console", daemon=True).start()


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass
    parser = argparse.ArgumentParser(description="Start local RecallLeaf (续页) memory service.")
    parser.add_argument(
        "--data",
        type=Path,
        default=default_database(),
        help="Database path, separate from other editions.",
    )
    parser.add_argument(
        "--port", type=int, default=8765, help="Local port (0 chooses an available port)."
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Start without opening owner UI (for bridge only).",
    )
    options = parser.parse_args(argv)
    if options.data.is_symlink():
        parser.error("selected database may not be a symbolic link")
    if os.name != "nt":
        os.umask(0o077)
    options.data.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        server = MemoryHTTPServer(options.data, options.port)
    except OSError as exc:
        if _is_port_unavailable_error(exc):
            err_code = getattr(exc, "winerror", None) or exc.errno
            print(
                f"端口 {options.port} 已被占用或受系统端口策略限制，已运行中的续页（RecallLeaf）实例保持不受影响。\n"
                f"提示：若你已经打开了另一个续页窗口，直接在原窗口输入 o 回车即可重新打开浏览器；\n"
                f"若需并行启动第二个窗口，请使用：python -m public_memory --port 8766（或 --port 0）。\n"
                f"Port {options.port} is already in use or restricted by OS socket policy (code {err_code}). "
                f"Close the other instance or run with --port 8766 (or --port 0).",
                file=sys.stderr,
            )
            sys.exit(2)
        raise
    with server:
        if not options.no_browser and not webbrowser.open(server.launch_url(desktop=False)):
            print("未能自动打开默认浏览器。请先设置系统默认浏览器，或在下方输入 o 回车重试。")
        print(f"续页 RecallLeaf {__version__} 本机服务已启动：{server.base_url}")
        print(f"本机档案位置：{options.data}")
        if options.data.parent.name == "MnemosynePublic":
            print("提示：已自动沿用既有 0.1.x 本机档案库（未迁移或重置原有数据）。")
        if not options.no_browser and sys.stdin is not None and sys.stdin.isatty():
            print("日常操作：输入 o 回车可重新打开管理页；输入 s 查看状态；输入 h 查看帮助；输入 q 或按 Ctrl+C 安全停止服务。")
            _start_console_reopen_listener(server)
        else:
            print("按 Ctrl+C 停止本机服务 (Ctrl+C to stop)。")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("续页 RecallLeaf 本机服务已安全停止 (RecallLeaf local service stopped).")


if __name__ == "__main__":
    main()
