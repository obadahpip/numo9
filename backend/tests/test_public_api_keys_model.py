"""W-01-T04 — ``ApiKey``: the plain key ``n9_<mode>_<prefix>_<secret>`` is returned once and
never stored (only an HMAC-SHA256 of the secret, peppered), the prefix is public and unique,
scopes are validated against the catalogue, revocation records who and when, and the audit
history masks the hash."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.public_api import keys
from numo9.public_api.models import ApiKey
from numo9.tenancy.context import org_context
from tests.public_api_helpers import issue_key, org_and_owner

pytestmark = pytest.mark.django_db


def test_plain_key_is_never_stored() -> None:
    org, owner = org_and_owner()
    key, plain = issue_key(org, ["accounting:read"], created_by=owner)
    parsed = keys.parse(plain)
    assert parsed is not None and (parsed.mode, parsed.prefix) == ("live", key.prefix)
    assert len(parsed.secret) == 43 and plain.startswith(f"n9_live_{key.prefix}_")
    assert key.key_hash == keys.hash_secret(parsed.secret) != parsed.secret
    assert keys.matches(parsed.secret, key.key_hash)
    assert not keys.matches(parsed.secret[:-1] + "x", key.key_hash)
    # Nothing in the row — or anywhere in the table — holds the secret or the plain key.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT row_to_json(k)::text FROM public_api_apikey k WHERE id = %s", [key.pk]
        )
        (row,) = cursor.fetchone()
    assert parsed.secret not in row and plain not in row
    with org_context(org):
        events = AuditEvent.objects.filter(object_id=str(key.public_id))
        assert events.count() == 1
        changes = events.get().changes
    assert changes["key_hash"][1] == {"masked": True}
    assert parsed.secret not in str(changes)


def test_test_mode_and_display_prefix() -> None:
    org, _ = org_and_owner()
    key, plain = issue_key(org, ["accounting:read"], mode="test")
    assert plain.startswith("n9_test_") and key.display_prefix == f"n9_test_{key.prefix}…"


def test_hash_depends_on_the_pepper(settings: Any) -> None:
    secret = "a" * 43
    first = keys.hash_secret(secret)
    settings.NUMO9_API_KEY_PEPPER = "another pepper"
    assert keys.hash_secret(secret) != first


def test_scopes_validated_sorted_and_required() -> None:
    org, _ = org_and_owner()
    key, _plain = issue_key(org, ["tax:read", "accounting:read", "tax:read"])
    assert key.scopes == ["accounting:read", "tax:read"]
    with pytest.raises(ValidationError) as unknown:
        issue_key(org, ["accounting:delete"])
    assert unknown.value.error_dict["scopes"][0].code == "public_api.key.unknown_scope"
    with pytest.raises(ValidationError) as empty:
        issue_key(org, [])
    assert empty.value.error_dict["scopes"][0].code == "public_api.key.no_scope"


def test_prefix_unique_and_revoke() -> None:
    org, owner = org_and_owner()
    key, _plain = issue_key(org)
    other, _other_plain = issue_key(org)
    assert key.prefix != other.prefix
    assert key.is_active
    with org_context(org):
        key.revoke(by=owner)
        stored = ApiKey.objects.get(pk=key.pk)
    assert stored.revoked_by == owner and stored.revoked_at is not None and not stored.is_active


def test_parse_rejects_other_shapes() -> None:
    assert keys.parse("n9_live_short_secret") is None
    assert keys.parse("sk_live_" + "a" * 50) is None
    assert keys.parse("n9_prod_ABCDEFGH_" + "a" * 43) is None
