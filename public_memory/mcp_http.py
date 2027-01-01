"""RecallLeaf (续页) stateless Streamable HTTP MCP handler (2024-11-05 through 2026-07-28).

Supports all 8 scoped Agent tools:
  - memory_brief (lightweight startup brief)
  - memory_search / memory_read (on-demand long-term retrieval)
  - memory_import (separate permission-gated generic import)
  - note_list / note_read / note_write / note_edit (autonomous Agent journal & handoff)
"""
from __future__ import annotations

import base64
import binascii
import json

from .importer import MAX_IMPORT_BYTES, prepare_import
from .mcp import (
    BRIEF_FILTER_SLOTS,
    GRANT_ID,
    MAX_B64,
    MAX_LIMIT,
    MAX_QUERY,
    NOTE_STATUSES,
    NOTE_TYPES,
    TOOLS,
    error,
    result,
    tool_result,
)
from . import __version__
from .store import IdempotencyConflictError, SourceConflictError, _UNSET

HTTP_MCP_VERSIONS = (
    "2024-11-05",
    "2025-03-26",
    "2025-06-18",
    "2025-11-25",
    "2026-07-28",
)
SERVER_INFO = {"name": "recallleaf-public-memory", "version": __version__}
ALLOWED_HTTP_MCP_METHODS = frozenset(
    (
        "ping",
        "initialize",
        "server/discover",
        "tools/list",
        "tools/call",
        "notifications/initialized",
    )
)
ALLOWED_TOOL_NAMES = frozenset(tool["name"] for tool in TOOLS)


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _redact(obj, token: str | None):
    if not token:
        return obj
    if isinstance(obj, str):
        return obj.replace(token, "[redacted]")
    if isinstance(obj, list):
        return [_redact(v, token) for v in obj]
    if isinstance(obj, dict):
        return {k: _redact(v, token) for k, v in obj.items()}
    return obj


def _format_public_item(value: dict, token: str | None) -> dict:
    item = {
        "id": value["grant_id"],
        "excerpt": _redact(value["excerpt"], token),
    }
    for key in ("citation", "time_bucket", "record_kind", "brief_slot"):
        if key in value and isinstance(value[key], str):
            item[key] = _redact(value[key], token)
    return item


def handle_mcp_http_request(
    store,
    token: str | None,
    payload: object,
    *,
    protocol_header: str | None = None,
    required_trust_zone: str | None = None,
    via_remote: bool = False,
    auth_context: dict | None = None,
) -> tuple[int, dict | None, dict[str, str]]:
    """Execute one stateless Streamable HTTP JSON-RPC 2.0 MCP message."""
    negotiated_version = (
        protocol_header if protocol_header in HTTP_MCP_VERSIONS else HTTP_MCP_VERSIONS[-1]
    )
    extra_headers = {"Mcp-Protocol-Version": negotiated_version}

    if not isinstance(payload, dict):
        return 400, error(None, -32600, "Invalid request"), extra_headers

    req_id = payload.get("id")
    identified = "id" in payload
    valid_id = isinstance(req_id, str) or type(req_id) is int
    if (
        payload.get("jsonrpc") != "2.0"
        or not isinstance(payload.get("method"), str)
        or _has_control_chars(payload["method"])
        or (identified and not valid_id)
    ):
        return 400, error(req_id if valid_id else None, -32600, "Invalid request"), extra_headers

    method = payload["method"]
    params = payload.get("params", {})
    if method in ALLOWED_HTTP_MCP_METHODS:
        extra_headers["Mcp-Method"] = method

    if not identified:
        return 202, None, extra_headers

    if not isinstance(params, dict):
        return 200, error(req_id, -32602, "Invalid params"), extra_headers

    if method == "ping":
        return 200, result(req_id, {}), extra_headers

    if method == "initialize":
        version = params.get("protocolVersion")
        if not isinstance(version, str):
            return 200, error(req_id, -32602, "Invalid initialization"), extra_headers
        chosen = version if version in HTTP_MCP_VERSIONS else HTTP_MCP_VERSIONS[-1]
        extra_headers["Mcp-Protocol-Version"] = chosen
        return (
            200,
            result(
                req_id,
                {
                    "protocolVersion": chosen,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER_INFO,
                },
            ),
            extra_headers,
        )

    if method == "server/discover":
        return (
            200,
            result(
                req_id,
                {
                    "protocolVersion": "2026-07-28",
                    "serverInfo": SERVER_INFO,
                    "capabilities": {"tools": {"listChanged": False}},
                    "tools": TOOLS,
                },
            ),
            extra_headers,
        )

    if method == "tools/list":
        if params.get("cursor"):
            return 200, error(req_id, -32602, "Invalid cursor"), extra_headers
        return 200, result(req_id, {"tools": TOOLS}), extra_headers

    if method != "tools/call":
        return 200, error(req_id, -32601, "Method not found"), extra_headers

    name = params.get("name")
    args = params.get("arguments", {})
    if not isinstance(name, str) or _has_control_chars(name) or not isinstance(args, dict):
        return 200, error(req_id, -32602, "Invalid params"), extra_headers
    if name in ALLOWED_TOOL_NAMES:
        extra_headers["Mcp-Name"] = name

    if name == "memory_brief":
        if not args.keys() <= {"max_items_per_section", "max_chars", "include_notes"}:
            return 200, result(req_id, tool_result("Invalid brief arguments.", True)), extra_headers
        try:
            brief = store.startup_brief(
                token,
                max_items_per_section=args.get("max_items_per_section", 5),
                max_chars=args.get("max_chars", 2400),
                include_notes=args.get("include_notes", True),
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                via_mcp=True,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Requested memory is unavailable.", True)), extra_headers
        except ValueError:
            return 200, result(req_id, tool_result("Invalid brief arguments.", True)), extra_headers
        return 200, result(req_id, tool_result(_redact(brief, token))), extra_headers

    if name == "memory_search":
        if not {"query"} <= args.keys() <= {"query", "limit", "brief_slot"}:
            return 200, result(req_id, tool_result("Invalid search arguments.", True)), extra_headers
        query = args.get("query")
        limit = args.get("limit", 5)
        brief_slot = args.get("brief_slot")
        if (
            not isinstance(query, str)
            or not query.strip()
            or len(query) > MAX_QUERY
            or type(limit) is not int
            or not 1 <= limit <= MAX_LIMIT
            or (brief_slot is not None and brief_slot not in BRIEF_FILTER_SLOTS)
        ):
            return 200, result(req_id, tool_result("Invalid search arguments.", True)), extra_headers
        try:
            rows = store.search(
                token,
                query,
                limit,
                brief_slot=brief_slot,
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                via_mcp=True,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Requested memory is unavailable.", True)), extra_headers
        except ValueError:
            return 200, result(req_id, tool_result("Invalid search arguments.", True)), extra_headers
        items = [_format_public_item(row, token) for row in rows]
        return 200, result(req_id, tool_result({"results": items})), extra_headers

    if name == "memory_read":
        if set(args) != {"id"}:
            return 200, result(req_id, tool_result("Invalid read arguments.", True)), extra_headers
        grant_id = args.get("id")
        if not isinstance(grant_id, str) or not GRANT_ID.fullmatch(grant_id):
            return 200, result(req_id, tool_result("Invalid grant ID.", True)), extra_headers
        try:
            row = store.read(
                token,
                grant_id,
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                via_mcp=True,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Requested memory is unavailable.", True)), extra_headers
        if row is None:
            return 200, result(req_id, tool_result("Requested memory is unavailable.", True)), extra_headers
        return 200, result(req_id, tool_result(_format_public_item(row, token))), extra_headers

    if name == "memory_import":
        if not {"filename", "data_b64", "mode"} <= args.keys() <= {
            "filename",
            "data_b64",
            "mode",
            "idempotency_key",
        }:
            return 200, result(req_id, tool_result("Invalid import arguments.", True)), extra_headers
        filename = args.get("filename")
        data_b64 = args.get("data_b64")
        mode = args.get("mode")
        idem = args.get("idempotency_key")
        if (
            not isinstance(filename, str)
            or not isinstance(data_b64, str)
            or len(data_b64) > MAX_B64
            or mode not in ("original", "text", "records")
        ):
            return 200, result(req_id, tool_result("Invalid import arguments.", True)), extra_headers
        try:
            store.check_import_permission(
                token,
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Import permission is unavailable.", True)), extra_headers
        try:
            raw = base64.b64decode(data_b64, validate=True)
            if not 1 <= len(raw) <= MAX_IMPORT_BYTES:
                raise ValueError("size")
            records = prepare_import(filename, raw, mode)
            count = store.agent_import_records(
                token,
                records,
                idempotency_key=idem,
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Import permission is unavailable.", True)), extra_headers
        except IdempotencyConflictError:
            return (
                200,
                result(
                    req_id,
                    tool_result(
                        "Idempotency key conflict: this key was already used with different content or a retracted batch.",
                        True,
                    ),
                ),
                extra_headers,
            )
        except SourceConflictError:
            return (
                200,
                result(
                    req_id,
                    tool_result(
                        "Import conflict: duplicate or conflicting records within the submitted batch.",
                        True,
                    ),
                ),
                extra_headers,
            )
        except (ValueError, binascii.Error, UnicodeError, json.JSONDecodeError):
            return 200, result(req_id, tool_result("Import was rejected.", True)), extra_headers
        except RuntimeError:
            return (
                200,
                result(
                    req_id,
                    tool_result("Import not confirmed. Check the owner archive before retrying.", True),
                ),
                extra_headers,
            )
        return 200, result(req_id, tool_result({"imported": count})), extra_headers

    if name == "note_list":
        if not args.keys() <= {"scope", "note_type", "query", "limit"}:
            return 200, result(req_id, tool_result("Invalid note list arguments.", True)), extra_headers
        try:
            notes = store.agent_list_notes(
                token,
                scope=args.get("scope", "all"),
                note_type=args.get("note_type"),
                query=args.get("query", ""),
                limit=args.get("limit", 20),
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                via_mcp=True,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Requested notes are unavailable.", True)), extra_headers
        except ValueError:
            return 200, result(req_id, tool_result("Invalid note list arguments.", True)), extra_headers
        return 200, result(req_id, tool_result({"notes": _redact(notes, token)})), extra_headers

    if name == "note_read":
        if set(args) != {"id"}:
            return 200, result(req_id, tool_result("Invalid note read arguments.", True)), extra_headers
        item_id = args.get("id")
        if not isinstance(item_id, str) or not GRANT_ID.fullmatch(item_id):
            return 200, result(req_id, tool_result("Invalid note ID.", True)), extra_headers
        try:
            item = store.agent_read_note(
                token,
                item_id,
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                via_mcp=True,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Requested note is unavailable.", True)), extra_headers
        if item is None:
            return 200, result(req_id, tool_result("Requested note is unavailable.", True)), extra_headers
        return 200, result(req_id, tool_result(_redact(item, token))), extra_headers

    if name == "note_write":
        if not {"note_type", "title", "body"} <= args.keys() <= {
            "note_type",
            "title",
            "body",
            "tags",
            "related_grant_ids",
            "idempotency_key",
        }:
            return 200, result(req_id, tool_result("Invalid note arguments.", True)), extra_headers
        if args.get("note_type") not in NOTE_TYPES:
            return 200, result(req_id, tool_result("Invalid note arguments.", True)), extra_headers
        try:
            out = store.agent_write_note(
                token,
                args["note_type"],
                args["title"],
                args["body"],
                tags=args.get("tags", ()),
                related_grant_ids=args.get("related_grant_ids", ()),
                idempotency_key=args.get("idempotency_key"),
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Note write permission is unavailable.", True)), extra_headers
        except IdempotencyConflictError:
            return (
                200,
                result(
                    req_id,
                    tool_result(
                        "Idempotency key conflict: this key was already used with different content.",
                        True,
                    ),
                ),
                extra_headers,
            )
        except ValueError:
            return 200, result(req_id, tool_result("Note was rejected.", True)), extra_headers
        return 200, result(req_id, tool_result(_redact(out, token))), extra_headers

    if name == "note_edit":
        if not {"id", "expected_version"} <= args.keys() <= {
            "id",
            "expected_version",
            "note_type",
            "title",
            "body",
            "tags",
            "status",
        }:
            return 200, result(req_id, tool_result("Invalid note edit arguments.", True)), extra_headers
        if (
            not isinstance(args.get("id"), str)
            or not GRANT_ID.fullmatch(args["id"])
            or ("note_type" in args and args["note_type"] not in NOTE_TYPES)
            or ("status" in args and args["status"] not in NOTE_STATUSES)
        ):
            return 200, result(req_id, tool_result("Invalid note edit arguments.", True)), extra_headers
        try:
            out = store.agent_edit_note(
                token,
                args["id"],
                expected_version=args["expected_version"],
                title=args["title"] if "title" in args else _UNSET,
                body=args["body"] if "body" in args else _UNSET,
                note_type=args["note_type"] if "note_type" in args else _UNSET,
                tags=args["tags"] if "tags" in args else _UNSET,
                status=args["status"] if "status" in args else _UNSET,
                required_trust_zone=required_trust_zone,
                via_remote=via_remote,
                auth_context=auth_context,
            )
        except PermissionError:
            return 200, result(req_id, tool_result("Note edit permission is unavailable.", True)), extra_headers
        except (KeyError, ValueError):
            return 200, result(req_id, tool_result("Note edit was rejected.", True)), extra_headers
        return 200, result(req_id, tool_result(_redact(out, token))), extra_headers

    return 200, error(req_id, -32602, "Unknown tool"), extra_headers
