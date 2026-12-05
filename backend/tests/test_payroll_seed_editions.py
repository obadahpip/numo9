"""N-12-T12 — seeded fixture editions: 2026 January and July.

Acceptance (fixture test): YMPE 74,600; exemption 3,500; CPP 5.95 %; max 4,230.45; CPP2 4 % to
YAMPE 85,000, max 416.00; EI MIE 68,900, 1.63 %, max 1,123.07, employer × 1.4, QC EI 1.30 %;
QPP 6.3 %, max 4,479.30, QPP2 4 %; QPIP 0.430 % / 0.602 % to 103,000. Also: both editions load
through the command, validate cleanly, July takes over on 1 July, and every figure and the
metadata are flagged "as confirmed by client/CRA T4127" (unconfirmed seed).
"""

from __future__ import annotations

import datetime as dt
import io
import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.management import call_command

from numo9.payroll.jurisdictions import PROVINCES
from numo9.payroll.models import EditionStatus, PayrollEdition
from numo9.payroll.parser import parse_edition
from numo9.payroll.resolver import edition_for
from numo9.payroll.seed import SEED_FILES
from numo9.payroll.validators import validate_document

CONFIRMATION = "as confirmed by client/CRA T4127"

EXPECTED = {
    ("CPP", "ympe"): "74600",
    ("CPP", "basic_exemption"): "3500",
    ("CPP", "rate"): "0.0595",
    ("CPP", "max_contribution"): "4230.45",
    ("CPP2", "rate"): "0.04",
    ("CPP2", "yampe"): "85000",
    ("CPP2", "max_contribution"): "416.00",
    ("EI", "mie"): "68900",
    ("EI", "rate"): "0.0163",
    ("EI", "max_premium"): "1123.07",
    ("EI", "employer_multiplier"): "1.4",
    ("EI_QC", "rate"): "0.013",
    ("QPP", "rate"): "0.063",
    ("QPP", "max_contribution"): "4479.30",
    ("QPP2", "rate"): "0.04",
    ("QPIP", "employee_rate"): "0.0043",
    ("QPIP", "employer_rate"): "0.00602",
    ("QPIP", "max_insurable"): "103000",
}


@pytest.mark.compliance
@pytest.mark.parametrize("path", SEED_FILES, ids=lambda p: p.name)
def test_seed_file_is_valid_and_flagged(path: Path) -> None:
    data = path.read_bytes()
    result = parse_edition(data, path.name)
    assert result.errors == [] and result.document is not None
    assert validate_document(result.document) == []
    meta = result.document.metadata
    assert meta.confirmation == CONFIRMATION and meta.confirmed == "no"
    assert "UNCONFIRMED" in meta.notes
    raw = json.loads(data)
    for sheet in (
        "federal",
        "provinces",
        "provincial_constants",
        "statutory",
        "misc",
        "claim_codes",
    ):
        assert all(CONFIRMATION in row["note"] for row in raw[sheet]), sheet
    assert {r.jurisdiction for r in result.document.provinces} == set(PROVINCES)


@pytest.mark.compliance
@pytest.mark.django_db
def test_seed_editions_load_with_the_plan_constants() -> None:
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    january, july = PayrollEdition.objects.order_by("effective_from")
    assert (january.name, july.name) == ("T4127 January 2026", "T4127 July 2026")
    assert january.status == EditionStatus.SUPERSEDED and july.status == EditionStatus.ACTIVE
    assert edition_for("ON", dt.date(2026, 6, 30)) == january
    assert edition_for("ON", dt.date(2026, 7, 17)) == july
    for edition in (january, july):
        stored = {(r.plan, r.code): r.value for r in edition.statutoryconstants.all()}
        for key, value in EXPECTED.items():
            assert stored[key] == Decimal(value), (edition.name, key)
        assert edition.metadata["confirmation"] == CONFIRMATION
        federal = list(edition.federalbrackets.order_by("lower"))
        assert federal[0].rate == Decimal("0.14") and federal[-1].rate == Decimal("0.33")
    # re-running is a no-op
    out = io.StringIO()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=out)
    assert out.getvalue().count("skipped") == 2
