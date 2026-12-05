"""M-01-T18 — ``manage.py rotate_pii_key``.

Acceptance: after rotation every value decrypts with the new key; the old key is retired (every
value opens with a ring without it). Also: --check fails before and passes after, --dry-run
changes nothing, --reencrypt gives new data keys (ciphertext changes, values the same),
--retire refuses while values still use the old key and refuses the active key, the plain values
are never printed, only people tables are touched.
"""

from __future__ import annotations

import base64
import io
import json
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import override_settings

from numo9.people import pii
from numo9.security import crypto
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import SIN_A, SIN_B, worker

pytestmark = pytest.mark.django_db

OLD = base64.b64encode(b"o" * 32).decode()
NEW = base64.b64encode(b"n" * 32).decode()
BOTH = json.dumps({"2026-11": OLD, "2026-12": NEW})


def raw(row: Any) -> dict[str, str]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT sin, bank_account FROM people_worker WHERE id = %s", [row.pk])
        sin, account = cursor.fetchone()
    return {"sin": sin, "bank_account": account}


def run(*args: str) -> str:
    out = io.StringIO()
    call_command("rotate_pii_key", *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def rows() -> list[Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    made = []
    with override_settings(FIELD_ENCRYPTION_KEYS=BOTH, FIELD_ENCRYPTION_ACTIVE_KEY="2026-11"):
        for organisation, sin in ((org, SIN_A), (other, SIN_B)):
            row = worker(organisation, sin=sin)
            with org_context(organisation):
                pii.set_bank(row, "003", "12345", "0004521")
                row.save()
            made.append(row)
    return made


def test_rotation_moves_every_value_and_retires_the_old_key(rows: list[Any]) -> None:
    assert {crypto.key_id_of(v) for r in rows for v in raw(r).values()} == {"2026-11"}
    with override_settings(FIELD_ENCRYPTION_KEYS=BOTH, FIELD_ENCRYPTION_ACTIVE_KEY="2026-12"):
        with pytest.raises(CommandError, match="not on the active key"):
            run("--check")
        before = {r.pk: raw(r) for r in rows}
        assert "would change" in run("--dry-run")
        assert {r.pk: raw(r) for r in rows} == before
        with pytest.raises(CommandError, match="still use 2026-11"):
            run("--retire", "2026-11")
        out = run()
        assert "re-wrapped 8 value(s) under 2026-12" in out
        assert SIN_A not in out and "0004521" not in out
        assert "check: every SIN / bank value is on the active key" in run("--check")
        assert "remove it from NUMO9_FIELD_ENCRYPTION_KEYS" in run("--retire", "2026-11")
        with pytest.raises(CommandError, match="active key"):
            run("--retire", "2026-12")
    only_new = json.dumps({"2026-12": NEW})
    with override_settings(FIELD_ENCRYPTION_KEYS=only_new, FIELD_ENCRYPTION_ACTIVE_KEY="2026-12"):
        for row, sin in zip(rows, (SIN_A, SIN_B), strict=True):
            with org_context(row.organisation):
                fresh = type(row).objects.get(pk=row.pk)
                assert pii.plain_sin(fresh) == sin
                assert pii.plain_bank(fresh) == pii.Bank("003", "12345", "0004521")


def test_reencrypt_gives_new_data_keys(rows: list[Any]) -> None:
    with override_settings(FIELD_ENCRYPTION_KEYS=BOTH, FIELD_ENCRYPTION_ACTIVE_KEY="2026-11"):
        before = raw(rows[0])
        assert "re-encrypted 8 value(s)" in run("--reencrypt")
        after = raw(rows[0])
        assert after["sin"] != before["sin"]
        assert after["sin"].split(":")[3] != before["sin"].split(":")[3]  # new value ciphertext
        assert crypto.decrypt(after["sin"], "people.Worker.sin") == SIN_A
