"""RecallLeaf (续页) 0.3.0 Privacy Rules, Multi-Channel Access & Precedence Engine.

Strict precedence hierarchy (enforced in both batch preview/apply and runtime reads):
  1. Single-record explicit deny (`explicit_deny`)
  2. Sensitive-record exclusion (`sensitive_exclude` override OR active sensitive exclusion rule)
  3. Explicit single-record allow (`explicit_allow` override or manual excerpt grant)
  4. Active long-term allow rule (`privacy_rules` with effect='allow')
  5. Default deny (`default_deny`)

Channels explicitly distinguished everywhere:
  - `local_read`: Local direct reading / local agent stdio access
  - `web_sync`: Controlled local static Web sync export (OFF by default, never cloud)
  - `mcp_share`: Local MCP tool sharing (brief / search / read)
  - `cloud_analysis`: Cloud / remote model gateway analysis
"""
from __future__ import annotations

import json
import re

CHANNELS = ("local_read", "web_sync", "mcp_share", "cloud_analysis")
CHANNEL_SET = frozenset(CHANNELS)
CHANNEL_LABELS_ZH = {
    "local_read": "本地读取",
    "web_sync": "网站同步（本机静态）",
    "mcp_share": "MCP 共享",
    "cloud_analysis": "云端模型分析",
}

RULE_EFFECTS = frozenset(("allow", "deny", "sensitive_exclude"))
OVERRIDE_MODES = frozenset(("explicit_deny", "sensitive_exclude", "explicit_allow"))
SOURCE_RELIABILITIES = frozenset(("original", "supplement", "derived", "unverified"))
AUTHOR_ATTRIBUTION_STATUSES = frozenset(("verified", "owner_confirmed", "unknown"))
EXCERPT_MODES = frozenset(("title_only", "summary_auto", "explicit_template"))
THEME_MODES = frozenset(("system", "light", "dark"))

MAX_FOLDER = 160
MAX_PARTICIPANTS = 24
MAX_PARTICIPANT = 64
MAX_RULE_NAME = 120
MAX_PRESET_NAME = 80
MAX_MODEL_NAME = 80
MAX_DEVICE_NAME = 80
MAX_EDIT_REASON = 240
MAX_CORRECTION_NOTE = 400

_DATE_RE = re.compile(r"^(?:19|20)\d{2}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?\Z")

DEFAULT_PERMISSION_PRESETS = (
    {
        "id": "preset-daily-brief",
        "name": "日常轻量对话",
        "description": "仅开放本地读取与 MCP 共享的轻量简报和按需检索，不开启导入、手记写入或云端分析。",
        "channels": ["local_read", "mcp_share"],
        "scopes": ["brief", "read"],
        "brief_slot": "preferences",
        "excerpt_mode": "summary_auto",
        "can_import": False,
        "can_write_notes": False,
        "trust_zone": "local_stdio",
        "builtin": True,
    },
    {
        "id": "preset-archive-organizer",
        "name": "深度资料整理",
        "description": "适合负责解析和整理聊天/文档并提交待核对队列的本机助手，开放导入与按需检索，仍受审阅队列把关。",
        "channels": ["local_read", "mcp_share"],
        "scopes": ["brief", "read", "import"],
        "brief_slot": "active",
        "excerpt_mode": "summary_auto",
        "can_import": True,
        "can_write_notes": False,
        "trust_zone": "local_stdio",
        "builtin": True,
    },
    {
        "id": "preset-handoff-partner",
        "name": "跨助手手记协作",
        "description": "允许助手读取已授权简报与手记，并自主撰写反思/交接手记，便于切换模型时保留思考脉络。",
        "channels": ["local_read", "mcp_share"],
        "scopes": ["brief", "read", "notes_read", "notes_write"],
        "brief_slot": "recent",
        "excerpt_mode": "summary_auto",
        "can_import": False,
        "can_write_notes": True,
        "trust_zone": "local_stdio",
        "builtin": True,
    },
    {
        "id": "preset-cloud-minimal",
        "name": "云端模型最小化分析",
        "description": "面向远程或云端模型：仅传标题级或显式摘要，禁止远程导入与写手记，建议叠加短时令牌与敏感排除。",
        "channels": ["cloud_analysis"],
        "scopes": ["brief", "read"],
        "brief_slot": "",
        "excerpt_mode": "title_only",
        "can_import": False,
        "can_write_notes": False,
        "trust_zone": "cloud_remote",
        "builtin": True,
    },
    {
        "id": "preset-local-web-sync",
        "name": "仅本机静态网站同步",
        "description": "仅用于生成离线本地静态阅读包，不开放 MCP 或云端分析通道。",
        "channels": ["local_read", "web_sync"],
        "scopes": ["read"],
        "brief_slot": "",
        "excerpt_mode": "summary_auto",
        "can_import": False,
        "can_write_notes": False,
        "trust_zone": "local_stdio",
        "builtin": True,
    },
)


def _clean_text(value: object, limit: int, field: str, *, empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    if "\x00" in value:
        raise ValueError(f"{field} contains invalid NUL character")
    text = value.strip()
    if not empty and not text:
        raise ValueError(f"{field} is required")
    if len(text) > limit:
        raise ValueError(f"{field} exceeds {limit} characters")
    return text


def normalize_folder(value: object) -> str:
    if value is None or value == "":
        return ""
    text = _clean_text(value, MAX_FOLDER, "source_folder", empty=True)
    text = text.replace("\\", "/").strip("/")
    if ".." in text.split("/") or re.match(r"^[A-Za-z]:", text):
        raise ValueError("source_folder must be a relative logical folder label, not an absolute path")
    return text


def normalize_participants(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = [part.strip() for part in re.split(r"[,，、;；]+", value) if part.strip()]
    elif isinstance(value, list):
        items = value
    else:
        raise ValueError("participants must be a list of text values")
    out: list[str] = []
    seen: set[str] = set()
    for raw in items:
        item = _clean_text(raw, MAX_PARTICIPANT, "participant")
        folded = item.casefold()
        if folded not in seen:
            seen.add(folded)
            out.append(item)
    if len(out) > MAX_PARTICIPANTS:
        raise ValueError(f"participants exceeds {MAX_PARTICIPANTS} entries")
    return out


def normalize_channels(value: object, *, allow_empty: bool = False) -> list[str]:
    if value is None:
        return [] if allow_empty else ["local_read", "mcp_share"]
    if not isinstance(value, (list, tuple, set, frozenset)):
        raise ValueError("channels must be a list")
    out: list[str] = []
    for ch in value:
        if not isinstance(ch, str) or ch not in CHANNEL_SET:
            raise ValueError(f"channel must be one of {', '.join(CHANNELS)}")
        if ch not in out:
            out.append(ch)
    if not out and not allow_empty:
        raise ValueError("at least one channel is required")
    return out


def normalize_source_reliability(value: object, *, default: str = "original") -> str:
    if value is None or value == "":
        return default
    if not isinstance(value, str) or value not in SOURCE_RELIABILITIES:
        raise ValueError(f"source_reliability must be one of {', '.join(sorted(SOURCE_RELIABILITIES))}")
    return value


def infer_author_attribution(
    provenance: dict | None,
    *,
    explicit_status: str | None = None,
    imported_by_agent: bool = False,
) -> str:
    """Detect whether source/author attribution is verified, owner-confirmed, or unknown.

    Per RecallLeaf 0.1.8 cross-project learning guidance:
    when imported/external records lack author alias and conversation/channel provenance,
    never silently assume attribution; surface `unknown` for owner review.
    """
    if explicit_status is not None:
        if explicit_status not in AUTHOR_ATTRIBUTION_STATUSES:
            raise ValueError("invalid author_attribution_status")
        return explicit_status
    if provenance is None:
        return "unknown" if imported_by_agent else "verified"
    actor = str(provenance.get("source_actor_alias") or "").strip()
    channel = str(provenance.get("source_channel") or "").strip()
    conv = str(provenance.get("source_conversation_ref") or "").strip()
    stype = str(provenance.get("source_type") or "").strip()
    if actor:
        return "verified"
    if stype in ("chat", "export") and not actor and not (channel and conv):
        return "unknown"
    if imported_by_agent and not actor:
        return "unknown"
    return "verified"


def _clean_str_list(value: object, field: str, limit: int = 128, max_items: int = 32) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        items = [part.strip() for part in re.split(r"[,，;；]+", value) if part.strip()]
    elif isinstance(value, list):
        items = value
    else:
        raise ValueError(f"{field} must be a list of strings")
    out: list[str] = []
    for raw in items:
        item = _clean_text(raw, limit, field)
        if item not in out:
            out.append(item)
    if len(out) > max_items:
        raise ValueError(f"{field} exceeds {max_items} items")
    return out


def normalize_criteria(criteria: object) -> dict:
    """Validate and normalize multi-dimensional privacy filter criteria."""
    if criteria is None:
        return {}
    if not isinstance(criteria, dict):
        raise ValueError("criteria must be an object")
    allowed = {
        "sources",
        "source_types",
        "source_channels",
        "date_from",
        "date_to",
        "participants",
        "tags",
        "record_kinds",
        "thread_keys",
        "folders",
        "source_reliabilities",
        "review_statuses",
        "author_attribution_statuses",
        "query",
    }
    extra = set(criteria) - allowed
    if extra:
        raise ValueError(f"unsupported criteria fields: {', '.join(sorted(extra))}")

    out: dict = {}
    for list_key in (
        "sources",
        "source_types",
        "source_channels",
        "participants",
        "tags",
        "record_kinds",
        "thread_keys",
        "folders",
        "source_reliabilities",
        "review_statuses",
        "author_attribution_statuses",
    ):
        vals = _clean_str_list(criteria.get(list_key), list_key)
        if vals:
            out[list_key] = vals

    for dkey in ("date_from", "date_to"):
        val = criteria.get(dkey)
        if val is not None and val != "":
            ds = _clean_text(val, 10, dkey)
            if not _DATE_RE.fullmatch(ds):
                raise ValueError(f"{dkey} must use YYYY, YYYY-MM, or YYYY-MM-DD")
            out[dkey] = ds

    if out.get("date_from") and out.get("date_to") and out["date_from"] > out["date_to"]:
        raise ValueError("date_from cannot be later than date_to")

    q = criteria.get("query")
    if q is not None and q != "":
        out["query"] = _clean_text(q, 256, "query")
    return out


def _record_date_key(record: dict) -> str:
    raw = str(record.get("occurred_at") or record.get("created_at") or "")
    return raw[:10]


def record_matches_criteria(record: dict, criteria: dict) -> bool:
    """Return True iff `record` satisfies every non-empty criterion in `criteria`."""
    if not criteria:
        return True
    prov = record.get("provenance") or {}
    cont = record.get("continuity") or {}

    if "sources" in criteria:
        sname = str(prov.get("source_name") or "").casefold()
        if not any(s.casefold() == sname or s.casefold() in sname for s in criteria["sources"]):
            return False

    if "source_types" in criteria:
        stype = str(prov.get("source_type") or "")
        if stype not in criteria["source_types"]:
            return False

    if "source_channels" in criteria:
        sch = str(prov.get("source_channel") or "").casefold()
        if not any(c.casefold() == sch for c in criteria["source_channels"]):
            return False

    rdate = _record_date_key(record)
    if "date_from" in criteria:
        dfrom = criteria["date_from"]
        if not rdate or rdate[: len(dfrom)] < dfrom:
            return False
    if "date_to" in criteria:
        dto = criteria["date_to"]
        if not rdate or rdate[: len(dto)] > dto:
            return False

    if "participants" in criteria:
        rparts = {p.casefold() for p in (record.get("participants") or [])}
        actor = str(prov.get("source_actor_alias") or "").strip().casefold()
        if actor:
            rparts.add(actor)
        wanted = {p.casefold() for p in criteria["participants"]}
        if not (rparts & wanted):
            return False

    if "tags" in criteria:
        rtags = {t.casefold() for t in (record.get("tags") or [])}
        wanted_tags = {t.casefold() for t in criteria["tags"]}
        if not (rtags & wanted_tags):
            return False

    if "record_kinds" in criteria:
        if record.get("record_kind") not in criteria["record_kinds"]:
            return False

    if "thread_keys" in criteria:
        tkey = str(cont.get("thread_key") or "")
        if tkey not in criteria["thread_keys"]:
            return False

    if "folders" in criteria:
        rfolder = str(record.get("source_folder") or "").strip("/").casefold()
        matched_folder = False
        for f in criteria["folders"]:
            nf = f.strip("/").casefold()
            if rfolder == nf or rfolder.startswith(nf + "/"):
                matched_folder = True
                break
        if not matched_folder:
            return False

    if "source_reliabilities" in criteria:
        if record.get("source_reliability", "original") not in criteria["source_reliabilities"]:
            return False

    if "review_statuses" in criteria:
        if record.get("review_status", "confirmed") not in criteria["review_statuses"]:
            return False

    if "author_attribution_statuses" in criteria:
        if record.get("author_attribution_status", "verified") not in criteria["author_attribution_statuses"]:
            return False

    if "query" in criteria:
        q = criteria["query"].casefold()
        hay = " ".join(
            [
                str(record.get("title") or ""),
                str(record.get("body") or ""),
                " ".join(record.get("tags") or []),
                " ".join(record.get("participants") or []),
                str(record.get("source_folder") or ""),
                str(prov.get("source_name") or ""),
                str(prov.get("source_actor_alias") or ""),
            ]
        ).casefold()
        terms = [t for t in q.split() if t]
        if not terms or not all(t in hay for t in terms):
            return False

    return True


def rule_applies_to_agent(rule: dict, agent: dict | None, channel: str | None = None) -> bool:
    """Check whether a long-term privacy rule targets a specific agent/model/device/purpose/channel."""
    rule_channels = rule.get("channels") or []
    if channel is not None and rule_channels and channel not in rule_channels:
        return False

    if rule.get("effect") == "sensitive_exclude":
        # Sensitive exclusion rules apply globally unless narrowed to a specific agent/model/device.
        if agent is None:
            return True
        if rule.get("agent_id") and rule["agent_id"] != agent["id"]:
            return False
        if rule.get("model_name") and rule["model_name"].casefold() != str(agent.get("model_name") or "").casefold():
            return False
        if rule.get("device_name") and rule["device_name"].casefold() != str(agent.get("device_name") or "").casefold():
            return False
        return True

    if agent is None:
        return bool(rule.get("agent_id") is None)
    if rule.get("agent_id") and rule["agent_id"] != agent["id"]:
        return False
    if rule.get("model_name") and rule["model_name"].casefold() != str(agent.get("model_name") or "").casefold():
        return False
    if rule.get("device_name") and rule["device_name"].casefold() != str(agent.get("device_name") or "").casefold():
        return False
    if rule.get("purpose") and rule["purpose"].casefold() not in str(agent.get("purpose") or "").casefold():
        return False
    return True


def record_protection_reason(
    record: dict,
    overrides: list[dict],
    rules: list[dict],
    *,
    agent: dict | None = None,
    channel: str | None = None,
) -> tuple[str | None, str | None]:
    """Return `(protection_kind, source_id)` if a record is protected against batch/rule allow.

    Checks strict precedence:
      1. Single-record `explicit_deny` (global or matching agent/channel)
      2. Single-record `sensitive_exclude` (global or matching agent/channel)
      3. Active `privacy_rules` with `effect='sensitive_exclude'` or `effect='deny'`
    """
    rid = record["id"]
    for ov in overrides:
        if ov["record_id"] != rid:
            continue
        if ov["override_mode"] != "explicit_deny":
            continue
        if ov.get("agent_id") and (agent is None or ov["agent_id"] != agent["id"]):
            continue
        if ov.get("channel") and channel is not None and ov["channel"] != channel:
            continue
        return ("explicit_deny", ov["id"])

    for ov in overrides:
        if ov["record_id"] != rid:
            continue
        if ov["override_mode"] != "sensitive_exclude":
            continue
        if ov.get("agent_id") and (agent is None or ov["agent_id"] != agent["id"]):
            continue
        if ov.get("channel") and channel is not None and ov["channel"] != channel:
            continue
        return ("sensitive_exclude", ov["id"])

    for rule in rules:
        if not rule.get("enabled", True):
            continue
        if rule.get("effect") not in ("sensitive_exclude", "deny"):
            continue
        if not rule_applies_to_agent(rule, agent, channel=channel):
            continue
        if record_matches_criteria(record, rule.get("criteria") or {}):
            return (rule["effect"], rule["id"])

    return (None, None)


def synthesize_rule_excerpt(
    record: dict,
    *,
    excerpt_mode: str = "summary_auto",
    template: str = "",
) -> str:
    """Create a bounded, owner-controlled excerpt for batch/long-term rule grants."""
    title = str(record.get("title") or "").strip()
    body = str(record.get("body") or "").strip()
    if excerpt_mode == "title_only":
        return title[:400] or "（无标题记录）"
    if excerpt_mode == "explicit_template" and template.strip():
        rendered = template.strip().replace("{title}", title).replace("{summary}", body[:240])
        return rendered[:1200]
    # summary_auto: concise bounded excerpt (title + first 280 chars of body)
    if not body:
        return title[:400]
    snippet = re.sub(r"\s+", " ", body)[:280]
    if len(body) > 280:
        snippet = snippet.rstrip() + "…"
    return f"{title}：{snippet}"[:600]


def agent_channel_for_transport(*, trust_zone: str, via_remote: bool, via_mcp: bool) -> str:
    """Map runtime transport to one of the four explicit privacy channels."""
    if via_remote or trust_zone in ("cloud_remote", "cloud_llm"):
        return "cloud_analysis"
    if via_mcp:
        return "mcp_share"
    return "local_read"


def serialize_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
