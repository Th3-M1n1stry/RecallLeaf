"""Minimal zero-dependency RFC 7519 HS256 JWT verification for external OAuth/BFF proxies.

RecallLeaf does not embed a full OAuth 2.1 authorization server. When an owner deploys
an external HTTPS reverse proxy or OAuth BFF (e.g. for ChatGPT Web or Antigravity Remote),
that proxy can mint short-lived HS256 JWTs binding:
  - `sub`: active cloud_remote Agent ID in RecallLeaf
  - `aud`: exact configured gateway resource URL
  - `exp`: required UTC expiration timestamp (short TTL recommended)
  - `scope`: optional space-separated scope subset (can only narrow, never escalate)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

SCOPE_MAP = {
    "memory:brief": "brief",
    "memory:read": "read",
    "memory:import": "import",
    "notes:read": "notes_read",
    "notes:write": "notes_write",
}


class JWTValidationError(Exception):
    """Raised when an incoming JWT fails signature, claim, or expiry checks."""


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    if not isinstance(segment, str) or not segment:
        raise JWTValidationError("empty jwt segment")
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode((segment + padding).encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        raise JWTValidationError("invalid base64url segment") from None


def sign_hs256_jwt(claims: dict, secret: bytes) -> str:
    """Create a compact HS256 JWT (used by external proxy tooling and automated tests)."""
    if not isinstance(secret, (bytes, bytearray)) or len(secret) < 32:
        raise ValueError("HS256 secret must be at least 32 bytes")
    header = {"alg": "HS256", "typ": "JWT"}
    h_seg = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_seg = _b64url_encode(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    sig = hmac.new(bytes(secret), signing_input, hashlib.sha256).digest()
    return f"{h_seg}.{p_seg}.{_b64url_encode(sig)}"


def verify_hs256_jwt(
    token: str,
    secret: bytes,
    *,
    expected_audience: str,
    expected_issuer: str | None = None,
    now: float | None = None,
    leeway_seconds: int = 30,
) -> dict:
    """Verify an HS256 JWT and return validated agent_id and intersected scope set."""
    if not isinstance(token, str) or token.count(".") != 2 or len(token) > 4096:
        raise JWTValidationError("malformed jwt")
    if not isinstance(secret, (bytes, bytearray)) or len(secret) < 32:
        raise JWTValidationError("misconfigured verifier secret")
    if not expected_audience:
        raise JWTValidationError("expected audience is required")

    h_seg, p_seg, s_seg = token.split(".")
    try:
        header = json.loads(_b64url_decode(h_seg).decode("utf-8"))
        claims = json.loads(_b64url_decode(p_seg).decode("utf-8"))
        provided_sig = _b64url_decode(s_seg)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise JWTValidationError("invalid jwt json") from None

    if not isinstance(header, dict) or not isinstance(claims, dict):
        raise JWTValidationError("invalid jwt structure")
    if header.get("alg") != "HS256":
        raise JWTValidationError("unsupported jwt algorithm")

    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    expected_sig = hmac.new(bytes(secret), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise JWTValidationError("invalid jwt signature")

    current = time.time() if now is None else float(now)
    exp = claims.get("exp")
    if type(exp) not in (int, float) or current > float(exp) + leeway_seconds:
        raise JWTValidationError("jwt expired")

    nbf = claims.get("nbf")
    if nbf is not None:
        if type(nbf) not in (int, float) or current + leeway_seconds < float(nbf):
            raise JWTValidationError("jwt not yet valid")

    aud = claims.get("aud")
    if isinstance(aud, str):
        aud_ok = aud == expected_audience
    elif isinstance(aud, list):
        aud_ok = expected_audience in aud
    else:
        aud_ok = False
    if not aud_ok:
        raise JWTValidationError("jwt audience mismatch")

    if expected_issuer is not None and claims.get("iss") != expected_issuer:
        raise JWTValidationError("jwt issuer mismatch")

    sub = claims.get("sub")
    if not isinstance(sub, str) or not 1 <= len(sub) <= 64:
        raise JWTValidationError("invalid jwt subject")

    raw_scope = claims.get("scope")
    if raw_scope is None:
        # Fail-safe default when external token omits scope: brief + read only (no writes).
        scopes = frozenset(("brief", "read"))
    elif isinstance(raw_scope, str):
        mapped = set()
        for part in raw_scope.split():
            if part in SCOPE_MAP:
                mapped.add(SCOPE_MAP[part])
            elif part in SCOPE_MAP.values():
                mapped.add(part)
            else:
                raise JWTValidationError("unknown jwt scope")
        if not mapped:
            raise JWTValidationError("empty jwt scope")
        scopes = frozenset(mapped)
    else:
        raise JWTValidationError("invalid jwt scope")

    return {"agent_id": sub, "scopes": scopes, "jti": claims.get("jti")}
