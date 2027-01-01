"""RecallLeaf (续页) isolated Cloud-Agent Gateway (strictly opt-in, zero Owner API).

Security invariants:
1. ZERO `/owner/*`, UI, or attachment routes exist on this listener (hard 404).
2. Enforces trust-zone isolation: ONLY Agents provisioned with `trust_zone="cloud_remote"`
   are accepted; local tokens are rejected (403).
3. Supports BOTH:
   - Agent / short-lived scoped Bearer tokens (`rl_st_...` / base token)
   - Optional external OAuth/BFF proxy HS256 JWTs (`--jwt-hs256-secret-file` + `--resource-url`)
     validating `alg==HS256`, signature, `exp`, `nbf`, `aud`, optional `iss`, `sub`, and `scope`
     (scope can ONLY narrow permissions, NEVER escalate).
4. Dual-gate remote writes: remote import requires `can_import AND allow_remote_import`;
   remote Agent note write/edit requires `can_write_notes AND allow_remote_notes`.
5. Fail-closed TLS: non-loopback bind refuses to start without `--tls-cert/--tls-key`
   or explicit `--behind-tls-proxy`.
"""
from __future__ import annotations

import argparse
import base64
import binascii
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import ssl
import sys
from threading import RLock
from urllib.parse import parse_qs, urlsplit

from .importer import MAX_IMPORT_BYTES, prepare_import
from .jwt_auth import JWTValidationError, verify_hs256_jwt
from .mcp_http import handle_mcp_http_request
from .privacy_guard import SlidingWindowRateLimiter
from .server import (
    MAX_DRAIN_BYTES,
    MAX_REQUEST,
    _configure_exclusive_bind,
    _format_agent_item,
    _is_port_unavailable_error,
    _safe_header_pair,
    default_database,
)
from .snapshot import DatabaseServiceLock
from .store import (
    DEFAULT_BRIEF_MAX_CHARS,
    DEFAULT_RATE_LIMIT,
    IdempotencyConflictError,
    MemoryStore,
    SourceConflictError,
    _UNSET,
)


class _GatewayNotFound(Exception):
    pass


class _GatewayBadRequest(Exception):
    pass


class _GatewayUnauthorized(Exception):
    pass


class _GatewayForbidden(Exception):
    pass


class _GatewayTooManyRequests(Exception):
    pass


def _is_loopback_host(host: str) -> bool:
    if host in ("127.0.0.1", "::1", "localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class CloudAgentGatewayServer(ThreadingHTTPServer):
    """Dedicated Agent-only HTTP/HTTPS gateway with zero Owner API surface."""

    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        _configure_exclusive_bind(self.socket)
        super().server_bind()

    def __init__(
        self,
        db_path: Path,
        host: str = "127.0.0.1",
        port: int = 0,
        *,
        allowed_hosts: tuple[str, ...] = (),
        allowed_origins: tuple[str, ...] = (),
        resource_url: str | None = None,
        authorization_servers: tuple[str, ...] = (),
        tls_cert: Path | None = None,
        tls_key: Path | None = None,
        behind_tls_proxy: bool = False,
        jwt_hs256_secret: bytes | None = None,
        jwt_issuer: str | None = None,
    ):
        if not _is_loopback_host(host) and not (tls_cert and tls_key) and not behind_tls_proxy:
            raise ValueError(
                "non-loopback gateway requires --tls-cert/--tls-key or explicit --behind-tls-proxy"
            )
        if bool(tls_cert) != bool(tls_key):
            raise ValueError("both --tls-cert and --tls-key must be provided together")
        if resource_url is not None and (
            not isinstance(resource_url, str)
            or any(ord(ch) < 0x20 or ord(ch) == 0x7F or ch == '"' for ch in resource_url)
        ):
            raise ValueError("invalid resource_url")
        if jwt_hs256_secret is not None:
            if len(jwt_hs256_secret) < 32:
                raise ValueError("jwt_hs256_secret must be at least 32 bytes")
            if not resource_url:
                raise ValueError("--resource-url (expected JWT aud) is required when JWT verification is enabled")

        self._db_service_lock = None
        super().__init__((host, port), CloudGatewayHandler)
        try:
            self.store = MemoryStore(db_path)
            self._db_service_lock = DatabaseServiceLock(db_path, exclusive=False)
            self._db_service_lock.acquire()
            if tls_cert and tls_key:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(certfile=str(tls_cert), keyfile=str(tls_key))
                self.socket = ctx.wrap_socket(self.socket, server_side=True)
                self.scheme = "https"
            else:
                self.scheme = "https" if behind_tls_proxy else "http"
        except Exception:
            self.server_close()
            raise

        self.bind_host = host
        self.store_lock = RLock()
        self.rate_limiter = SlidingWindowRateLimiter(window_seconds=60.0)
        default_hosts = {
            f"127.0.0.1:{self.server_port}",
            f"localhost:{self.server_port}",
        }
        if not _is_loopback_host(host):
            default_hosts.add(f"{host}:{self.server_port}")
            default_hosts.add(host)
        self.allowed_hosts = {h.lower() for h in allowed_hosts} | default_hosts
        self.allowed_origins = {o.lower() for o in allowed_origins}
        self.resource_url = resource_url
        self.authorization_servers = list(authorization_servers)
        self.jwt_hs256_secret = bytes(jwt_hs256_secret) if jwt_hs256_secret is not None else None
        self.jwt_issuer = jwt_issuer

    @property
    def base_url(self) -> str:
        return f"{self.scheme}://{self.bind_host}:{self.server_port}"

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


class CloudGatewayHandler(BaseHTTPRequestHandler):
    server_version = "RecallLeafGateway"
    sys_version = ""
    protocol_version = "HTTP/1.0"

    def setup(self):
        super().setup()
        self.connection.settimeout(10)
        self._body_consumed = False

    def log_message(self, *args):
        return

    def _drain_unread_body(self):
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

    def _respond(self, status: int, obj: object, *, extra_headers: dict[str, str] | None = None):
        if status >= 400:
            self._drain_unread_body()
        payload = (
            b""
            if obj is None
            else json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        self.send_response(status)
        if extra_headers:
            for k, v in extra_headers.items():
                pair = _safe_header_pair(k, v)
                if pair is not None:
                    self.send_header(pair[0], pair[1])
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if payload:
            self.wfile.write(payload)

    def _www_authenticate(self) -> dict[str, str]:
        if self.server.resource_url:
            meta = self.server.resource_url.rstrip("/") + "/.well-known/oauth-protected-resource"
            return {"WWW-Authenticate": f'Bearer resource_metadata="{meta}"'}
        return {"WWW-Authenticate": "Bearer"}

    def _audit_reject(self, action: str, outcome: str, *, agent_id: str | None = None) -> None:
        with self.server.store_lock:
            self.server.store.record_security_event(action, outcome=outcome, agent_id=agent_id)

    def _validate_boundary(self):
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0].lower() not in self.server.allowed_hosts:
            self._audit_reject("gateway.boundary", "invalid_host")
            raise _GatewayForbidden("invalid host")
        origins = self.headers.get_all("Origin", [])
        if origins:
            if len(origins) != 1:
                self._audit_reject("gateway.boundary", "invalid_origin")
                raise _GatewayForbidden("invalid origin")
            origin = origins[0].lower()
            allowed_same = {f"http://{hosts[0].lower()}", f"https://{hosts[0].lower()}"}
            if origin not in allowed_same and origin not in self.server.allowed_origins:
                self._audit_reject("gateway.boundary", "invalid_origin")
                raise _GatewayForbidden("invalid origin")
        if len(self.path) > 4096 or not self.path.startswith("/") or self.path.startswith("//"):
            raise _GatewayBadRequest("invalid request target")

    def _extract_bearer(self) -> tuple[str | None, dict | None]:
        if self.headers.get("X-Owner-Token") is not None:
            self._audit_reject("gateway.auth", "owner_token_forbidden")
            raise _GatewayForbidden("owner credentials forbidden on gateway")
        auth = self.headers.get_all("Authorization", [])
        if len(auth) != 1 or not auth[0].startswith("Bearer "):
            self._audit_reject("gateway.auth", "missing_bearer")
            raise _GatewayUnauthorized("bearer token required")
        raw_token = auth[0].split(" ", 1)[1]
        if not raw_token or any(ch.isspace() for ch in raw_token):
            self._audit_reject("gateway.auth", "invalid_token_format")
            raise _GatewayUnauthorized("invalid bearer token")

        if raw_token.count(".") == 2 and self.server.jwt_hs256_secret is not None:
            try:
                ctx = verify_hs256_jwt(
                    raw_token,
                    self.server.jwt_hs256_secret,
                    expected_audience=self.server.resource_url or "",
                    expected_issuer=self.server.jwt_issuer,
                )
                return None, ctx
            except JWTValidationError:
                self._audit_reject("gateway.auth", "invalid_jwt")
                raise _GatewayUnauthorized("invalid jwt") from None

        if not re.fullmatch(r"[A-Za-z0-9_.~-]{24,160}", raw_token):
            self._audit_reject("gateway.auth", "invalid_token_format")
            raise _GatewayUnauthorized("invalid bearer token")
        return raw_token, None

    def _check_policy_and_rate(self, token: str | None, auth_context: dict | None):
        s = self.server.store
        if s.get_kill_switch()["paused"]:
            s.record_security_event("gateway.access", outcome="paused")
            raise _GatewayForbidden("agent access paused")
        policy = s.authenticate_agent_policy(token, auth_context=auth_context)
        if policy is None:
            s.record_security_event("gateway.auth", outcome="invalid_or_revoked")
            raise _GatewayUnauthorized("invalid or revoked token")
        if policy["trust_zone"] != "cloud_remote":
            with s._transaction() as db:
                s._audit(db, "gateway.zone_block", agent_id=policy["id"], outcome="zone_denied")
            raise _GatewayForbidden("local agent token rejected by cloud gateway")
        allowed, _ = self.server.rate_limiter.allow(
            policy["id"], int(policy.get("max_requests_per_min", DEFAULT_RATE_LIMIT))
        )
        if not allowed:
            s.record_rate_limit(token, action="gateway.rate_limited", auth_context=auth_context)
            raise _GatewayTooManyRequests("rate limit exceeded")
        return policy

    def _body(self) -> dict:
        if self.headers.get("Transfer-Encoding"):
            raise _GatewayBadRequest("unsupported transfer encoding")
        if self.headers.get_content_type() != "application/json":
            raise _GatewayBadRequest("expected application/json")
        values = self.headers.get_all("Content-Length", [])
        if len(values) != 1 or not values[0].isdigit():
            raise _GatewayBadRequest("invalid content length")
        length = int(values[0])
        if not 0 < length <= MAX_REQUEST:
            raise _GatewayBadRequest("request exceeds limit")
        self._body_consumed = True
        value = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(value, dict):
            raise _GatewayBadRequest("expected an object")
        return value

    def _dispatch(self, method: str):
        try:
            self._validate_boundary()
            route = urlsplit(self.path)

            if route.path.startswith("/owner"):
                raise _GatewayNotFound

            if method == "GET" and route.path == "/.well-known/oauth-protected-resource" and not route.query:
                if not self.server.resource_url:
                    raise _GatewayNotFound
                doc = {
                    "resource": self.server.resource_url,
                    "bearer_methods_supported": ["header"],
                    "scopes_supported": [
                        "memory:brief",
                        "memory:read",
                        "memory:import",
                        "notes:read",
                        "notes:write",
                    ],
                }
                if self.server.authorization_servers:
                    doc["authorization_servers"] = self.server.authorization_servers
                self._respond(200, doc)
                return

            if method == "GET" and route.path == "/mcp":
                self._respond(405, {"error": "method not allowed"}, extra_headers={"Allow": "POST"})
                return

            token, auth_ctx = self._extract_bearer()
            with self.server.store_lock:
                self._check_policy_and_rate(token, auth_ctx)
                s = self.server.store

                if method == "POST" and route.path == "/mcp" and not route.query:
                    body = self._body()
                    status, resp_obj, extra = handle_mcp_http_request(
                        s,
                        token,
                        body,
                        protocol_header=self.headers.get("Mcp-Protocol-Version"),
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    self._respond(status, resp_obj, extra_headers=extra)
                    return

                if method == "GET" and route.path == "/v1/memory/brief":
                    query = parse_qs(route.query, keep_blank_values=False, max_num_fields=4)
                    if any(
                        k not in ("max_items", "max_chars", "include_notes") or len(v) != 1
                        for k, v in query.items()
                    ):
                        raise _GatewayBadRequest("invalid query")
                    max_items = int(query.get("max_items", ["5"])[0])
                    max_chars = int(query.get("max_chars", [str(DEFAULT_BRIEF_MAX_CHARS)])[0])
                    inc_raw = query.get("include_notes", ["1"])[0].lower()
                    if inc_raw not in ("0", "1", "true", "false"):
                        raise _GatewayBadRequest("invalid include_notes")
                    brief = s.startup_brief(
                        token,
                        max_items_per_section=max_items,
                        max_chars=max_chars,
                        include_notes=inc_raw in ("1", "true"),
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    self._respond(200, brief)
                    return

                if method == "GET" and route.path == "/v1/memory/search":
                    query = parse_qs(route.query, keep_blank_values=True, max_num_fields=4)
                    if any(k not in ("q", "limit", "brief_slot") or len(v) != 1 for k, v in query.items()):
                        raise _GatewayBadRequest("invalid query")
                    q = query.get("q", [""])[0]
                    limit = int(query.get("limit", ["20"])[0])
                    slot = query.get("brief_slot", [None])[0]
                    rows = s.search(
                        token,
                        q,
                        limit,
                        brief_slot=slot,
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    self._respond(200, {"results": [_format_agent_item(r) for r in rows]})
                    return

                m = re.fullmatch(r"/v1/memory/item/([a-zA-Z0-9_-]{1,100})", route.path)
                if method == "GET" and m and not route.query:
                    row = s.read(
                        token,
                        m.group(1),
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    if row is None:
                        raise _GatewayNotFound
                    self._respond(200, _format_agent_item(row))
                    return

                if method == "POST" and route.path == "/v1/memory/import" and not route.query:
                    s.check_import_permission(
                        token,
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    b = self._body()
                    encoded = b.get("data_b64")
                    filename = b.get("filename")
                    mode = b.get("mode")
                    idem = b.get("idempotency_key")
                    if (
                        not isinstance(encoded, str)
                        or not isinstance(filename, str)
                        or not isinstance(mode, str)
                        or len(encoded) > ((MAX_IMPORT_BYTES + 2) // 3) * 4
                    ):
                        raise _GatewayBadRequest("invalid import")
                    if idem is not None and not isinstance(idem, str):
                        raise _GatewayBadRequest("invalid idempotency_key")
                    raw = base64.b64decode(encoded, validate=True)
                    records = prepare_import(filename, raw, mode)
                    count = s.agent_import_records(
                        token,
                        records,
                        idempotency_key=idem,
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    self._respond(200, {"imported": count})
                    return

                if method == "GET" and route.path == "/v1/notes":
                    query = parse_qs(route.query, keep_blank_values=True, max_num_fields=5)
                    if any(
                        k not in ("scope", "note_type", "q", "limit") or len(v) != 1
                        for k, v in query.items()
                    ):
                        raise _GatewayBadRequest("invalid query")
                    notes = s.agent_list_notes(
                        token,
                        scope=query.get("scope", ["all"])[0],
                        note_type=query.get("note_type", [None])[0] or None,
                        query=query.get("q", [""])[0],
                        limit=int(query.get("limit", ["20"])[0]),
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        via_mcp=False,
                        auth_context=auth_ctx,
                    )
                    self._respond(200, {"notes": notes})
                    return

                m_note = re.fullmatch(r"/v1/notes/item/([a-zA-Z0-9_-]{1,100})", route.path)
                if method == "GET" and m_note and not route.query:
                    item = s.agent_read_note(
                        token,
                        m_note.group(1),
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        via_mcp=False,
                        auth_context=auth_ctx,
                    )
                    if item is None:
                        raise _GatewayNotFound
                    self._respond(200, item)
                    return

                if method == "POST" and route.path == "/v1/notes" and not route.query:
                    b = self._body()
                    out = s.agent_write_note(
                        token,
                        b.get("note_type"),
                        b.get("title"),
                        b.get("body"),
                        tags=b.get("tags", ()),
                        related_grant_ids=b.get("related_grant_ids", ()),
                        idempotency_key=b.get("idempotency_key"),
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    self._respond(200, out)
                    return

                if method == "POST" and route.path == "/v1/notes/edit" and not route.query:
                    b = self._body()
                    out = s.agent_edit_note(
                        token,
                        b.get("id"),
                        expected_version=b.get("expected_version"),
                        title=b["title"] if "title" in b else _UNSET,
                        body=b["body"] if "body" in b else _UNSET,
                        note_type=b["note_type"] if "note_type" in b else _UNSET,
                        tags=b["tags"] if "tags" in b else _UNSET,
                        status=b["status"] if "status" in b else _UNSET,
                        required_trust_zone="cloud_remote",
                        via_remote=True,
                        auth_context=auth_ctx,
                    )
                    self._respond(200, out)
                    return

                raise _GatewayNotFound

        except _GatewayNotFound:
            self._respond(404, {"error": "not found"})
        except _GatewayUnauthorized:
            self._respond(401, {"error": "authorization required"}, extra_headers=self._www_authenticate())
        except (_GatewayForbidden, PermissionError):
            self._respond(403, {"error": "access denied"})
        except _GatewayTooManyRequests:
            self._respond(429, {"error": "rate limit exceeded"})
        except KeyError:
            self._respond(404, {"error": "not found"})
        except IdempotencyConflictError:
            self._respond(409, {"error": "idempotency key conflict"})
        except SourceConflictError:
            self._respond(409, {"error": "import conflict"})
        except (_GatewayBadRequest, ValueError, binascii.Error, UnicodeError, json.JSONDecodeError):
            self._respond(400, {"error": "invalid request"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self._respond(500, {"error": "gateway error"})

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._respond(405, {"error": "method not allowed"})

    def do_OPTIONS(self):
        self._respond(405, {"error": "method not allowed"})


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass
    parser = argparse.ArgumentParser(
        description="Start isolated RecallLeaf (续页) Cloud-Agent Gateway (zero /owner/* routes)."
    )
    parser.add_argument("--data", type=Path, default=default_database(), help="RecallLeaf SQLite database path.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (non-loopback requires TLS or --behind-tls-proxy).")
    parser.add_argument("--port", type=int, default=8766, help="Gateway listen port.")
    parser.add_argument("--allowed-host", action="append", default=[], help="Allowed Host header value (repeatable).")
    parser.add_argument("--allowed-origin", action="append", default=[], help="Allowed Origin header value (repeatable).")
    parser.add_argument("--resource-url", help="Public HTTPS resource URL for RFC 9728 metadata & JWT aud.")
    parser.add_argument("--auth-server", action="append", default=[], help="External OAuth authorization server URL (repeatable).")
    parser.add_argument("--tls-cert", type=Path, help="TLS server certificate PEM path.")
    parser.add_argument("--tls-key", type=Path, help="TLS private key PEM path.")
    parser.add_argument("--behind-tls-proxy", action="store_true", help="Acknowledge traffic is terminated by a trusted HTTPS reverse proxy.")
    parser.add_argument("--jwt-hs256-secret-file", type=Path, help="Optional path to external HS256 shared secret (>=32 bytes) for OAuth BFF JWTs.")
    parser.add_argument("--jwt-issuer", help="Optional expected JWT iss claim when JWT verification is enabled.")
    args = parser.parse_args(argv)

    if args.data.is_symlink():
        parser.error("selected database may not be a symbolic link")
    secret_bytes = None
    if args.jwt_hs256_secret_file is not None:
        if args.jwt_hs256_secret_file.is_symlink() or not args.jwt_hs256_secret_file.is_file():
            parser.error("jwt secret file must be a regular non-symlink file")
        secret_bytes = args.jwt_hs256_secret_file.read_bytes().strip()

    try:
        server = CloudAgentGatewayServer(
            args.data,
            host=args.host,
            port=args.port,
            allowed_hosts=tuple(args.allowed_host),
            allowed_origins=tuple(args.allowed_origin),
            resource_url=args.resource_url,
            authorization_servers=tuple(args.auth_server),
            tls_cert=args.tls_cert,
            tls_key=args.tls_key,
            behind_tls_proxy=args.behind_tls_proxy,
            jwt_hs256_secret=secret_bytes,
            jwt_issuer=args.jwt_issuer,
        )
    except ValueError as exc:
        parser.error(str(exc))
    except OSError as exc:
        if _is_port_unavailable_error(exc):
            err_code = getattr(exc, "winerror", None) or exc.errno
            print(
                f"云端网关端口 {args.port} 已被占用或受系统端口策略限制，现有监听保持不受影响。\n"
                f"Gateway port {args.port} is already in use or restricted by OS socket policy (code {err_code}). "
                f"Choose another port with --port 8767 (or --port 0).",
                file=sys.stderr,
            )
            sys.exit(2)
        raise

    with server:
        print("RecallLeaf Cloud-Agent Gateway (no /owner routes):", server.base_url, "(Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("RecallLeaf Cloud-Agent Gateway stopped.")


if __name__ == "__main__":
    main()
