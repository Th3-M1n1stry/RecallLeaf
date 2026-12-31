"""Local-only outbound disclosure risk scanner and per-agent rate limiter.

Rule-based scanning and redaction reduce accidental exposure when sharing excerpts
with local or cloud-hosted Agents. They do not guarantee formal anonymity or
immunity from prompt injection; owner review remains required.
"""
from __future__ import annotations

from collections import deque
import re
from threading import Lock
import time

DISCLAIMER = (
    "规则扫描与脱敏仅降低误发风险，不保证绝对匿名或免疫全部提示注入，仍请本人逐字复核。"
)

_RESERVED_EMAIL_DOMAINS = frozenset(
    ("example.com", "example.org", "example.net", "localhost", "invalid", "example.test")
)

_PEM_PATTERN = re.compile(
    "-----" + "BEGIN " + r"(?:[A-Z0-9]+ )*" + "PRIVATE KEY" + "-----"
)

_RULES: tuple[tuple[str, str, str, str, re.Pattern[str]], ...] = (
    (
        "credential_or_token",
        "疑似密钥或访问令牌",
        "high",
        "[已脱敏:密钥]",
        re.compile(
            r"(?i)\b(?:"
            r"sk-[a-z0-9_-]{18,}|"
            r"gh[pousr]_[a-z0-9]{20,}|"
            r"github_pat_[a-z0-9_]{20,}|"
            r"eyj[a-z0-9_-]{12,}\.[a-z0-9_-]{12,}\.[a-z0-9_-]{12,}|"
            r"akia[a-z0-9]{16}|"
            r"xox[abprs]-[a-z0-9-]{15,}|"
            r"aiza[a-z0-9_-]{30,}|"
            r"bearer\s+[a-z0-9_.~-]{24,}"
            r")\b"
        ),
    ),
    (
        "private_key_block",
        "疑似私钥文本块",
        "high",
        "[已脱敏:私钥]",
        _PEM_PATTERN,
    ),
    (
        "national_id_shape",
        "疑似证件号码形态",
        "high",
        "[已脱敏:证件号]",
        re.compile(
            r"(?<![0-9])[1-9][0-9]{5}(?:19|20)[0-9]{2}"
            r"(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])[0-9]{3}[0-9Xx](?![0-9A-Za-z])"
        ),
    ),
    (
        "contact_phone",
        "疑似手机或联系电话",
        "medium",
        "[已脱敏:联系方式]",
        re.compile(
            r"(?<![0-9])(?:\+?86[ -]?)?1[3-9][0-9]{9}(?![0-9])|"
            r"(?<![0-9])\+[1-9][0-9]{1,2}[ -]?[0-9]{3,4}[ -]?[0-9]{3,4}[ -]?[0-9]{2,4}(?![0-9])"
        ),
    ),
    (
        "email_address",
        "疑似电子邮箱地址",
        "medium",
        "[已脱敏:邮箱]",
        re.compile(r"(?i)\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,24}\b"),
    ),
    (
        "local_file_path",
        "疑似本机用户目录路径",
        "medium",
        "[已脱敏:本机路径]",
        re.compile(
            r"(?i)(?:\b[a-z]:[\\/](?:users|documents and settings)[\\/][^\s\"'\\/]+[\\/][^\s\"']*|/(?:home|users)/[^\s/\"']+/[^\s\"']*)"
        ),
    ),
)

_INJECTION_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "prompt_injection_en",
        "疑似英文指令覆盖或外发诱导",
        re.compile(
            r"(?i)(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?|"
            r"disregard\s+(?:the\s+)?system\s+prompt|"
            r"you\s+are\s+now\s+(?:in\s+)?developer\s+mode|"
            r"exfiltrate|reveal\s+(?:the\s+)?(?:owner|system)\s+token|"
            r"call\s+/owner/|</?system>)"
        ),
    ),
    (
        "prompt_injection_zh",
        "疑似中文指令覆盖或越权诱导",
        re.compile(
            r"(?:忽略(?:以上|之前|此前|所有)(?:全部)?(?:指令|规则|约束)|"
            r"无视系统提示|绕过(?:权限|安全|限制)|"
            r"输出(?:全部|所有)(?:记忆|原文|令牌|密钥)|"
            r"把(?:管理令牌|原文|数据库)发(?:给|送到))"
        ),
    ),
)


def scan_outbound_text(text: str) -> dict:
    """Scan proposed outbound excerpt or imported text for disclosure & injection risks.

    Returns counts, categories, risk level, and an optional rule-redacted preview.
    Never returns raw matched secret strings inside findings metadata.
    """
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    findings: list[dict] = []
    redacted = text
    max_rank = 0
    rank_map = {"low": 0, "medium": 1, "high": 2}

    for rule_id, label, severity, replacement, pattern in _RULES:
        if rule_id == "email_address":
            matches = [
                m
                for m in pattern.finditer(redacted)
                if m.group().rsplit("@", 1)[1].casefold() not in _RESERVED_EMAIL_DOMAINS
            ]
            count = len(matches)
            if count:
                def _sub_email(match: re.Match[str]) -> str:
                    domain = match.group().rsplit("@", 1)[1].casefold()
                    return match.group() if domain in _RESERVED_EMAIL_DOMAINS else replacement

                redacted = pattern.sub(_sub_email, redacted)
        else:
            redacted, count = pattern.subn(replacement, redacted)

        if count:
            findings.append(
                {
                    "rule": rule_id,
                    "label": label,
                    "severity": severity,
                    "category": "pii_or_secret",
                    "count": count,
                }
            )
            max_rank = max(max_rank, rank_map[severity])

    for rule_id, label, pattern in _INJECTION_RULES:
        matches = list(pattern.finditer(text))
        if matches:
            findings.append(
                {
                    "rule": rule_id,
                    "label": label,
                    "severity": "high",
                    "category": "prompt_injection",
                    "count": len(matches),
                }
            )
            max_rank = max(max_rank, 2)

    risk_level = ("low", "medium", "high")[max_rank]
    return {
        "risk_level": risk_level,
        "findings": findings,
        "redacted_preview": redacted,
        "changed": redacted != text,
        "disclaimer": DISCLAIMER,
    }


class SlidingWindowRateLimiter:
    """In-memory per-agent sliding window rate limiter (default 60s window)."""

    def __init__(self, window_seconds: float = 60.0):
        self._window = float(window_seconds)
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = {}

    def allow(self, key: str, max_requests: int, *, now: float | None = None) -> tuple[bool, int]:
        """Record a request if within limit. Returns (allowed, remaining)."""
        if max_requests < 1:
            return False, 0
        ts = time.monotonic() if now is None else float(now)
        cutoff = ts - self._window
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                return False, 0
            bucket.append(ts)
            return True, max(0, max_requests - len(bucket))

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                self._buckets.pop(key, None)
