"""Bounded owner-mediated generic import. No platform-specific parsers or code execution."""
from __future__ import annotations

import json
from pathlib import PurePosixPath

MAX_IMPORT_BYTES = 8 * 1024 * 1024
MAX_RECORDS = 100
IMPORT_FIELDS = {
    "title",
    "body",
    "tags",
    "provenance",
    "occurred_at",
    "kind",
    "continuity",
    "evidence",
    "folder",
    "source_folder",
    "participants",
    "source_reliability",
    "supersedes_record_id",
    "correction_note",
}
SOURCE_FIELDS = {
    "source_name",
    "source_type",
    "external_id",
    "source_channel",
    "source_actor_alias",
    "source_conversation_ref",
}
CONTINUITY_FIELDS = {"thread_key", "sequence_no", "continuity_state", "gap_note"}
EVIDENCE_FIELDS = {
    "original_record_id",
    "original_sha256",
    "original_record_version",
    "locator",
    "source_quote",
}


def _name(filename):
    if (
        not isinstance(filename, str)
        or not filename
        or len(filename) > 160
        or any(c in filename for c in ("/", chr(92), ":", chr(0), chr(10), chr(13)))
        or filename in (".", "..")
    ):
        raise ValueError("expected simple file name")
    return PurePosixPath(filename)


def _original(filename, data, media_type):
    return {"filename": filename, "media_type": media_type, "data": data}


def _structured(filename, text):
    envelope = json.loads(text)
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"schema_version", "records"}
        or type(envelope["schema_version"]) is not int
        or envelope["schema_version"] != 1
    ):
        raise ValueError("expected version 1 records envelope")
    records = envelope["records"]
    if not isinstance(records, list) or not 1 <= len(records) <= MAX_RECORDS:
        raise ValueError("invalid record batch")
    normalized = []
    for record in records:
        if (
            not isinstance(record, dict)
            or set(record) - IMPORT_FIELDS
            or not {"title", "body"} <= record.keys()
        ):
            raise ValueError("invalid record")
        source = record.get("provenance")
        if source is None:
            source = {"source_name": filename, "source_type": "export", "external_id": None}
        if (
            not isinstance(source, dict)
            or set(source) - SOURCE_FIELDS
            or not {"source_name", "source_type"} <= source.keys()
        ):
            raise ValueError("invalid provenance")
        cleaned_source = {
            k: v
            for k, v in source.items()
            if k in ("source_name", "source_type") or v is not None
        }
        item = {**record, "provenance": cleaned_source}
        if "folder" in item and "source_folder" not in item:
            item["source_folder"] = item.pop("folder")
        elif "folder" in item:
            item.pop("folder")
        for opt_key in (
            "kind",
            "occurred_at",
            "source_folder",
            "participants",
            "source_reliability",
            "supersedes_record_id",
            "correction_note",
        ):
            if opt_key in item and item[opt_key] is None:
                item.pop(opt_key)
        if "continuity" in item:
            cont = item["continuity"]
            if cont is None:
                item.pop("continuity")
            elif not isinstance(cont, dict) or set(cont) - CONTINUITY_FIELDS:
                raise ValueError("invalid continuity metadata")
        if "evidence" in item:
            ev = item["evidence"]
            if ev is None:
                item.pop("evidence")
            elif not isinstance(ev, dict) or set(ev) - EVIDENCE_FIELDS:
                raise ValueError("invalid evidence metadata")
        normalized.append(item)
    return normalized


def prepare_import(filename: str, data: bytes, mode: str) -> list[dict]:
    """Normalize an explicitly selected import mode. No type detection or format interpretation."""
    path = _name(filename)
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_IMPORT_BYTES:
        raise ValueError("empty or oversized import")
    if mode == "records":
        return _structured(filename, data.decode("utf-8-sig"))
    if mode == "text":
        text = data.decode("utf-8-sig")
        if not text.strip() or chr(0) in text or len(text) > 1_048_576:
            raise ValueError("invalid UTF-8 text")
        return [
            {
                "title": path.stem or filename,
                "body": text,
                "tags": [],
                "provenance": {"source_name": filename, "source_type": "txt"},
                "attachment": _original(filename, data, "text/plain"),
            }
        ]
    if mode != "original":
        raise ValueError("explicit import mode required")
    return [
        {
            "title": path.stem or filename,
            "body": "Original preserved locally as an attachment. No parsing or extraction has been performed.",
            "tags": [],
            "provenance": {"source_name": filename, "source_type": "other"},
            "attachment": _original(filename, data, "application/octet-stream"),
        }
    ]
