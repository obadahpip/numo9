"""G-08-T19 — corporate tax compliance fixtures: tests/fixtures/compliance/t2/*.yaml — the T2
fixture (ccpc_on_basic, G-08-T18) and short year, multi-province, non-CCPC, loss application and
loss year. Each case's corporation is built from the file (corptax_compliance.build), computed,
compared with every expected figure of the file to the cent, then confirmed: the provision posted
and the loss carry-forward table must match too. 100 % must pass.

Every case is Numo9's worked expectation, marked pending client verification in the file."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.provision import confirm
from numo9.corptax.versions import compute

from .corptax_compliance import build, check, check_after_confirm, load_cases

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]
CASES = load_cases()


def test_every_required_case_is_there() -> None:
    names = {case["name"] for case in CASES}
    assert {
        "ccpc_on_basic",
        "short_year",
        "multi_province",
        "non_ccpc",
        "loss_application",
        "loss_year",
    } <= names
    for case in CASES:
        assert case["verification"]["status"] in ("pending_client_verification", "client_verified")


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_case(case: dict[str, Any]) -> None:
    org = build(case)
    loss = case.get("loss_to_apply")
    version = compute(
        org,
        case["tax_year"],
        **({"loss_to_apply": Decimal(loss)} if loss is not None else {}),
    )
    check(case, version)
    confirmed = confirm(org, case["tax_year"], number=version.number, attested=True)
    check_after_confirm(case, org, confirmed)
