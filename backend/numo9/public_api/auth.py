"""Authentication of the public API (W-01-T05 API keys; T06 adds OAuth 2.0 tokens).

Both mechanisms end in one ``Principal`` — the credential, its organisation, its scopes and the
user it acts as — which ``PublicAPIView`` puts into the tenant context for the whole request
(ADR-0019 § Tenancy) and the permission class checks (T07).

**API keys** (``Authorization: Bearer n9_live_<prefix>_<secret>``):

1. the key is parsed (a malformed ``n9_…`` value → 401);
2. the row is found by its public prefix — across organisations, before any tenant is known
   (``ApiKey`` has no row-level security, see the model);
3. the secret's HMAC is compared with the stored hash in constant time (a hash is computed even
   when no row matched, so timing doesn't reveal which prefixes exist);
4. a revoked or expired key, a key whose mode doesn't match its organisation (test keys work only
   on sandbox organisations, T29) → 401 — **immediately**: nothing positive is cached;
5. ``last_used_at`` is refreshed at most once a minute (one UPDATE, no audit line).

A bearer value that doesn't start with ``n9_`` is left to the next authentication class (OAuth).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

from . import keys
from .errors import UNAUTHENTICATED
from .models import ApiKey

KEY_PREFIX = "n9_"
LAST_USED_EVERY = timedelta(minutes=1)
_DUMMY_HASH = "0" * 64


@dataclass(frozen=True)
class Principal:
    """Who is calling: one credential of one organisation (ADR-0019 § Credentials)."""

    kind: str  # "api_key" | "oauth"
    id: str  # public id of the API key or the OAuth client
    name: str
    organisation: Any
    scopes: frozenset[str]
    user: Any = None  # the user it acts as (delegated OAuth) or who created it (records)
    delegated: bool = False  # True: the user's own permissions also apply (authorisation code)
    mode: str = "live"
    record: Any = field(default=None, compare=False, repr=False)

    def audit_meta(self) -> dict[str, str]:
        return {"kind": self.kind, "id": self.id, "name": self.name}


def bearer_token(request: Request) -> str | None:
    header = str(request.META.get("HTTP_AUTHORIZATION", ""))
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


def _failed() -> AuthenticationFailed:
    return AuthenticationFailed(UNAUTHENTICATED.text(), code="authentication_failed")


def mode_allowed(key_mode: str, organisation: Any) -> bool:
    """Test keys only on sandbox organisations; live keys never on them (T29)."""
    from .sandbox import is_sandbox

    return (key_mode == "test") == is_sandbox(organisation)


def touch(key: ApiKey) -> None:
    now = timezone.now()
    if key.last_used_at is None or now - key.last_used_at >= LAST_USED_EVERY:
        ApiKey._base_manager.filter(pk=key.pk).update(last_used_at=now)


class ApiKeyAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> tuple[Any, Principal] | None:
        token = bearer_token(request)
        if token is None or not token.startswith(KEY_PREFIX):
            return None
        parsed = keys.parse(token)
        if parsed is None:
            raise _failed()
        key = (
            ApiKey._base_manager.select_related("organisation", "created_by")
            .filter(prefix=parsed.prefix, deleted_at__isnull=True)
            .first()
        )
        if key is None:
            keys.matches(parsed.secret, _DUMMY_HASH)  # same work as a real comparison
            raise _failed()
        if not keys.matches(parsed.secret, key.key_hash) or parsed.mode != key.mode:
            raise _failed()
        if not key.is_active or not mode_allowed(key.mode, key.organisation):
            raise _failed()
        touch(key)
        if key.mode == "test":  # T29: API use keeps the developer's sandbox (a demo) alive
            from numo9.demo.purge import touch as keep_alive

            keep_alive(key.organisation)
        user = key.created_by if key.created_by is not None else AnonymousUser()
        principal = Principal(
            kind="api_key",
            id=str(key.public_id),
            name=key.name,
            organisation=key.organisation,
            scopes=frozenset(key.scopes),
            user=key.created_by,
            mode=key.mode,
            record=key,
        )
        return user, principal

    def authenticate_header(self, request: Request) -> str:
        return 'Bearer realm="numo9"'
