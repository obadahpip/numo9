"""N-03-T03 — ``T4BoxCode`` reference table: T4 / T4A / RL-1 boxes and other-information codes
with descriptions (English and French), seeded.

Acceptance: seeded; French descriptions present (the "FR descriptions keys"). Also: idempotent
re-seed (text refreshed, removed rows deactivated), the "included in" box of codes, database
checks, platform data (not organisation-owned), the picker search by code and by words in either
language.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.payroll.box_codes import find, load_seed, search, seed_box_codes
from numo9.payroll.models import BoxKind, SlipType, T4BoxCode
from numo9.tenancy.models import OrgOwnedModel

pytestmark = pytest.mark.django_db


def test_seeded_with_every_slip_and_french_text() -> None:
    rows = T4BoxCode.objects.filter(active=True)
    assert rows.count() == len(load_seed()["rows"]) == 86
    counts = {
        (slip, kind): rows.filter(slip=slip, kind=kind).count()
        for slip, kind in (("T4", "box"), ("T4", "code"), ("T4A", "box"), ("RL1", "box"))
    }
    assert counts == {("T4", "box"): 22, ("T4", "code"): 28, ("T4A", "box"): 13, ("RL1", "box"): 23}
    for row in rows:
        assert row.title and row.title_fr and row.description and row.description_fr, row.code
    # The boxes the card lists, and the other-information codes it names.
    t4 = set(rows.filter(slip=SlipType.T4).values_list("code", flat=True))
    assert {"14", "16", "16A", "17", "17A", "18", "20", "22", "24", "26", "44", "46", "52"} <= t4
    assert {"55", "56", "30", "34", "36", "40", "42", "66", "67", "68", "69", "71", "77"} <= t4
    assert {"85", "87"} <= t4
    assert find("T4A", "048").title == "Fees for services"
    assert find("RL1", "W").title_fr == "Véhicule à moteur"


def test_included_in_box() -> None:
    assert find("T4", "40").included_in == "14"
    assert find("T4", "34").included_in == "14"
    assert find("T4", "66").included_in == ""  # retiring allowances aren't in box 14
    assert find("RL1", "V").included_in == "A"
    assert find("T4", "14").kind == BoxKind.BOX and find("T4", "30").kind == BoxKind.CODE


def test_language_helpers() -> None:
    row = find("T4", "30")
    assert row.title_in("fr-ca") == "Pension et logement"
    assert row.title_in("en") == "Board and lodging"
    assert row.description_in("fr").startswith("Logement")
    assert str(row) == "T4 30 — Board and lodging"


def test_reseed_is_idempotent_refreshes_and_deactivates() -> None:
    assert seed_box_codes() == 0
    row = find("T4", "40")
    row.title = "Edited"
    row.save()
    T4BoxCode.objects.create(slip="T4", kind="code", code="99", title="Old", title_fr="Ancien")
    assert seed_box_codes() == 0
    assert find("T4", "40").title == "Other taxable allowances and benefits"
    assert find("T4", "99") is None
    assert T4BoxCode.objects.get(slip="T4", code="99").active is False


@pytest.mark.parametrize(
    "fields",
    [
        {"slip": "T5", "kind": "box", "code": "x1"},
        {"slip": "T4", "kind": "line", "code": "x2"},
        {"slip": "RL1", "kind": "code", "code": "x3"},  # only T4 has other-information codes
        {"slip": "T4", "kind": "box", "code": "14"},  # unique per slip
    ],
)
def test_database_checks(fields: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        T4BoxCode.objects.create(title="X", title_fr="X", **fields)


def test_platform_data() -> None:
    assert not issubclass(T4BoxCode, OrgOwnedModel)


def test_search_by_code_and_words() -> None:
    assert [r.code for r in search("40", slip="T4")][0] == "40"
    assert [r.code for r in search("16a")][0] == "16A"
    car = [(r.slip, r.code) for r in search("automobile")]
    assert ("T4", "34") in car
    assert ("RL1", "W") in [(r.slip, r.code) for r in search("véhicule")]
    lodging = [r.code for r in search("lodging", slip="T4")]
    assert lodging[0] == "30"
    assert [r.code for r in search("union dues", slip="RL1")] == ["F"]
    assert search("zzz-nothing") == []
    assert len(search("", slip="T4A")) == 13
