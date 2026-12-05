"""K-08-T10 — stale detection: after a new posting the ledger version is past the one the G-08
computation was computed at, and both statements show the out-of-date banner; recomputing and
reconfirming clears it."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.corptax.provision import confirm
from numo9.corptax.statement_builder import build
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.corptax.versions import compute

from .corptax_compliance import build as build_corporation
from .corptax_compliance import load_cases
from .corptax_helpers import journal

pytestmark = pytest.mark.django_db
CASE = next(case for case in load_cases() if case["name"] == "ccpc_on_basic")


@pytest.fixture
def org() -> Any:
    return build_corporation(CASE)


def codes(statement: Any) -> list[str]:
    return [alert["code"] for alert in statement.extras["alerts"]]


def test_banner_after_a_new_posting(org: Any) -> None:
    compute(org, 2026)
    confirm(org, 2026, number=1, attested=True)
    for report in (TAX_IS, TAX_BS):
        fresh = build(org, report, 2026, "tax")
        assert fresh.extras["stale"]["stale"] is False
        assert "tax_statements.stale" not in codes(fresh)
    journal(
        org,
        [("1010", "250.00", "0", "both"), ("4000", "0", "250.00", "both")],
        date=dt.date(2026, 11, 30),
    )
    for report in (TAX_IS, TAX_BS):
        statement = build(org, report, 2026, "tax")
        stale = statement.extras["stale"]
        assert stale["stale"] is True and [r["code"] for r in stale["reasons"]] == ["ledger"]
        assert stale["ledger_version"] != stale["computed_ledger_version"]
        alert = next(a for a in statement.extras["alerts"] if a["code"] == "tax_statements.stale")
        assert alert["level"] == "warning"
        assert "entries were posted after the corporate tax was computed" in alert["message"]
    # the confirmed figure stays on the line until reconfirmed
    rows = {r.key: r.values for r in build(org, TAX_IS, 2026, "tax").rows}
    assert str(rows["income_tax"][0]) == "19883.01"
    compute(org, 2026)
    pending = build(org, TAX_IS, 2026, "tax").extras["stale"]
    assert [r["code"] for r in pending["reasons"]] == ["newer_draft"]
    confirm(org, 2026, number=2, attested=True)
    done = build(org, TAX_IS, 2026, "tax")
    assert done.extras["stale"]["stale"] is False and "tax_statements.stale" not in codes(done)


def test_a_draft_goes_stale_too_and_no_computation_never_is(org: Any) -> None:
    none = build(org, TAX_IS, 2026, "tax")
    assert none.extras["stale"]["stale"] is False
    assert "tax_statements.no_computation" in codes(none)
    compute(org, 2026)
    journal(org, [("6080", "10.00", "0", "both"), ("1010", "0", "10.00", "both")])
    statement = build(org, TAX_IS, 2026, "tax")
    assert statement.extras["stale"]["stale"] is True
    assert {"tax_statements.stale", "tax_statements.draft_estimate"} <= set(codes(statement))
