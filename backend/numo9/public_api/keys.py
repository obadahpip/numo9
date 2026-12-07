"""API key format, generation and hashing (W-01-T04, ADR-0019 § Credentials).

A key is ``n9_<mode>_<prefix>_<secret>``:

- ``mode`` — ``live`` or ``test`` (test keys work only on sandbox organisations, W-01-T29);
- ``prefix`` — 8 random base62 characters, public: stored in clear, unique, shown in the UI
  and used to find the key (``n9_live_7Hq2kd9P…``);
- ``secret`` — 43 base64url characters (32 random bytes = 256 bits), shown **once**.

Only ``HMAC-SHA256(pepper, secret)`` is stored (``ApiKey.key_hash``). The pepper is
``NUMO9_API_KEY_PEPPER`` (secrets file), or derived from ``SECRET_KEY`` when unset, so a copy of
the table alone can't be used to test guesses. A slow hash (Argon2) is not used: the secret is
256 random bits, guessing is hopeless anyway, and every API call verifies a key (ADR-0019).
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import string
from dataclasses import dataclass

from django.conf import settings

MODES = ("live", "test")
PREFIX_LENGTH = 8
SECRET_BYTES = 32
KEY_RE = re.compile(
    r"^n9_(?P<mode>live|test)_(?P<prefix>[A-Za-z0-9]{8})_(?P<secret>[A-Za-z0-9_-]{43})$"
)
#: Anything shaped like a key, for leakage scanning (semgrep / gitleaks rules, W-01-T35).
LEAK_PATTERN = r"n9_(live|test)_[A-Za-z0-9]{8}_[A-Za-z0-9_-]{43}"
_BASE62 = string.ascii_letters + string.digits


@dataclass(frozen=True)
class ParsedKey:
    mode: str
    prefix: str
    secret: str


@dataclass(frozen=True)
class NewKey:
    """A freshly generated key: ``plain`` is shown once and never stored."""

    plain: str
    mode: str
    prefix: str
    key_hash: str


def pepper() -> bytes:
    configured = getattr(settings, "NUMO9_API_KEY_PEPPER", "")
    if configured:
        return str(configured).encode()
    return hmac.new(settings.SECRET_KEY.encode(), b"numo9.public_api.key", hashlib.sha256).digest()


def hash_secret(secret: str) -> str:
    return hmac.new(pepper(), secret.encode(), hashlib.sha256).hexdigest()


def parse(value: str) -> ParsedKey | None:
    match = KEY_RE.match(value.strip())
    if match is None:
        return None
    return ParsedKey(match["mode"], match["prefix"], match["secret"])


def generate(mode: str = "live") -> NewKey:
    if mode not in MODES:
        raise ValueError(f"Unknown key mode {mode!r}.")
    prefix = "".join(secrets.choice(_BASE62) for _ in range(PREFIX_LENGTH))
    secret = secrets.token_urlsafe(SECRET_BYTES)  # 43 characters
    return NewKey(f"n9_{mode}_{prefix}_{secret}", mode, prefix, hash_secret(secret))


def matches(secret: str, key_hash: str) -> bool:
    """Constant-time comparison of a presented secret with the stored hash."""
    return hmac.compare_digest(hash_secret(secret), key_hash)
