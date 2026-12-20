"""Canonical credential-shaped content policy for portable plugin scripts."""

from __future__ import annotations


SENSITIVE_TOKENS = (
    "access_token",
    "refresh_token",
    "api_key",
    "signed_url",
    "private_url",
    "credential",
)


def contains_sensitive_text(value: str) -> bool:
    lowered = value.lower()
    return any(token in lowered for token in SENSITIVE_TOKENS)


# A secret's *value*, not its name: `access_token=EAAB...`, `"api_key": "sk-..."`, a bearer header. Names alone are
# fine in error text ("ask Sid to add IG_HINGLISH_ACCESS_TOKEN"), and blocking on them threw away a whole metrics
# snapshot in the cloud on 2026-11-27.
import os as _os
import re as _re

_ASSIGNED = _re.compile(
    r"(?i)\b(access_token|refresh_token|api_key|apikey|client_secret|secret_key|password|x-amz-signature|sig)"
    r"[\"']?\s*[=:]\s*[\"']?([A-Za-z0-9._~+/\-]{16,})")
_BEARER = _re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/\-]{16,}")
_SECRET_ENV = _re.compile(r"(?i)(token|secret|key|password)")


def leaks_secret_value(value: str, env: dict | None = None) -> bool:
    """True when text carries an actual credential: an assigned token-shaped value, a bearer header, or the value of
    any secret-named environment variable (12+ characters) currently set."""
    if _ASSIGNED.search(value) or _BEARER.search(value):
        return True
    env = _os.environ if env is None else env
    return any(len(v) >= 12 and v in value for k, v in env.items() if _SECRET_ENV.search(k))
