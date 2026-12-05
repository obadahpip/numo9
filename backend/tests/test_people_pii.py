"""M-01-T03 — SIN and bank details encrypted (S-03 EncryptedField, AES-256-GCM, key ring);
``sin_last3`` cached for masked display.

Acceptance: the database column contains ciphertext; the plain value is read only through the
service accessor (``numo9.people.pii``) — a scan of the people package finds no other reader.
Also: digits normalised, masks (``*** *** 286``, ``003 · 12345 · •••• 4521``), clearing, the
ciphertext is bound to its column (copied to another column it does not open), lookups other than
isnull refused, bank format rules, audit records "changed" without values.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from django.core.exceptions import FieldError, ValidationError
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.people import pii
from numo9.people.models import Worker
from numo9.security import crypto
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import SIN_A, worker

pytestmark = pytest.mark.django_db

SENSITIVE = ("sin", "bank_institution", "bank_transit", "bank_account")


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def raw_columns(row: Worker) -> dict[str, str]:
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT {', '.join(SENSITIVE)}, sin_last3 FROM people_worker WHERE id = %s",  # noqa: S608
            [row.pk],
        )
        values = cursor.fetchone()
    return dict(zip((*SENSITIVE, "sin_last3"), values, strict=True))


def saved(org: Organisation) -> Worker:
    maya = worker(org)
    with org_context(org):
        pii.set_sin(maya, "046 454-286")
        pii.set_bank(maya, "003", "12345", "0004521")
        maya.full_clean()
        maya.save()
        row: Worker = Worker.objects.get(pk=maya.pk)
        return row


def test_database_holds_ciphertext_and_accessor_returns_plain(org: Organisation) -> None:
    maya = saved(org)
    raw = raw_columns(maya)
    for name in SENSITIVE:
        assert crypto.is_ciphertext(raw[name]), name
        assert raw[name].split(":")[1] == crypto.key_ring().active
    assert SIN_A not in json.dumps(raw)
    assert raw["sin_last3"] == "286"
    assert pii.plain_sin(maya) == SIN_A
    assert pii.plain_bank(maya) == pii.Bank("003", "12345", "0004521")
    assert pii.has_sin(maya) and pii.has_bank(maya)


def test_masks(org: Organisation) -> None:
    maya = saved(org)
    assert pii.sin_masked(maya) == "*** *** 286"
    assert pii.bank_masked(maya) == "003 · 12345 · •••• 4521"
    with org_context(org):
        # Lists read only the cached digits: the mask works with the SIN column deferred.
        listed = Worker.objects.defer(*SENSITIVE).get(pk=maya.pk)
        assert pii.sin_masked(listed) == "*** *** 286"
        assert listed.get_deferred_fields() >= set(SENSITIVE)


def test_clearing(org: Organisation) -> None:
    maya = saved(org)
    with org_context(org):
        pii.set_sin(maya, "")
        pii.set_bank(maya, "", "", "")
        maya.save()
    assert raw_columns(maya) == dict.fromkeys((*SENSITIVE, "sin_last3"), "")
    assert pii.sin_masked(maya) == "" and pii.bank_masked(maya) == ""
    assert not pii.has_sin(maya) and not pii.has_bank(maya)


def test_ciphertext_is_bound_to_its_column(org: Organisation) -> None:
    maya = saved(org)
    raw = raw_columns(maya)
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt(raw["sin"], "people.Worker.bank_account")
    assert crypto.decrypt(raw["sin"], "people.Worker.sin") == SIN_A


def test_only_isnull_lookups(org: Organisation) -> None:
    with org_context(org), pytest.raises(FieldError):
        list(Worker.objects.filter(sin=SIN_A))


def test_bank_format_rules(org: Organisation) -> None:
    maya = worker(org)
    with org_context(org):
        pii.set_bank(maya, "03", "", "12ab")
        with pytest.raises(ValidationError) as caught:
            maya.full_clean()
    found = {f: [e.code for e in errs] for f, errs in caught.value.error_dict.items()}
    assert found == {
        "bank_institution": ["people.bank.format"],
        "bank_transit": ["people.bank.incomplete"],
        "bank_account": ["people.bank.format"],
    }


def test_audit_records_changes_without_values(org: Organisation) -> None:
    maya = saved(org)
    with org_context(org):
        pii.set_sin(maya, "130692544")
        maya.save()
        events = list(
            AuditEvent.objects.filter(object_type="people.Worker", object_id=str(maya.public_id))
        )
    text = json.dumps([e.changes for e in events])
    assert SIN_A not in text and "130692544" not in text and "0004521" not in text
    updated = [e for e in events if e.action == "people.worker.updated"][-1]
    assert updated.changes["sin"] == [{"masked": True}, {"masked": True}]
    assert updated.changes["sin_last3"] == [{"masked": True}, {"masked": True}]


# Attribute reads/writes of the encrypted columns outside the accessor module.
_DIRECT = re.compile(r"\.(sin|bank_institution|bank_transit|bank_account)\b(?!_)")
_ALLOWED = {"pii.py", "models.py"}  # the accessor, and the model's own field validation


def test_no_direct_access_outside_the_accessor() -> None:
    package = Path(pii.__file__).parent
    offenders = []
    for path in package.rglob("*.py"):
        if path.name in _ALLOWED or "migrations" in path.parts:
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if _DIRECT.search(line):
                offenders.append(f"{path.relative_to(package)}:{number}: {line.strip()}")
    assert offenders == []
