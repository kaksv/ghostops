"""Secret redaction for evidence before AI processing or storage."""
from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("bearer", re.compile(r"(?i)bearer\s+[a-z0-9\-._~+/]+=*")),
    ("aws_key", re.compile(r"(?i)AKIA[0-9A-Z]{16}")),
    ("api_key", re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*\S+", re.MULTILINE)),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]*")),
]


def redact(text: str, max_len: int = 4000) -> str:
    """Redact secret-like patterns and bound length. Idempotent: re-running
    on redacted output yields the same result (property-tested)."""
    out = text
    for name, pattern in PATTERNS:
        out = pattern.sub(f"[REDACTED:{name}]", out)
    if len(out) > max_len:
        out = out[:max_len] + "\n[truncated]"
    return out
