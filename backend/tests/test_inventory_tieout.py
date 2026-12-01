"""H-04-T17 — inventory tie-out: GL Inventory per account = valuation (Σ movement total cost of the
items posting there). The fixture (receipts, adjustment, transfer, reversal through the real
services) shows 0 difference; an injected mismatch (a manual journal to Inventory) is flagged by
``manage.py tieout_inventory`` (exit 1) and by the exceptions rule INVENTORY_GL_MISMATCH."""

from __future__ import annotations

import datetime as dt
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.core.management import CommandError, call_command

from numo9.assurance.rules.base import evaluate, registry
from numo9.inventory.fixtures import load_fixture
from numo9.inventory.tieout import differences, tieout

pytestmark = pytest.mark.django_db
NOW = dt.datetime(2026, 12, 31, 12, tzinfo=ZoneInfo("America/Toronto"))


def test_fixture_ties_out_with_zero_difference() -> None:
    org = load_fixture()
    rows = tieout(org)
    [inventory] = rows
    assert inventory.account.code == "1200"
    # 40 chairs @ 57.95 + 6 tables @ 310 − 2 damaged chairs @ 57.95; the transfer moves value
    # between locations of one account; the reversed adjustment nets to zero.
    expected = 38 * 57.95 + 6 * 310
    assert float(inventory.valuation) == pytest.approx(expected)
    assert inventory.gl == inventory.valuation and inventory.difference == 0
    assert differences(org) == []
    assert evaluate(org, "INVENTORY_GL_MISMATCH", now=NOW) == []


def test_command_passes_on_the_fixture() -> None:
    out = StringIO()
    call_command("tieout_inventory", "--load", stdout=out)
    assert "GL Inventory = valuation" in out.getvalue()
    assert "ok   Inventory tie-out fixture" in out.getvalue()


def test_injected_mismatch_is_flagged() -> None:
    out = StringIO()
    with pytest.raises(CommandError, match="1 account"):
        call_command("tieout_inventory", "--load", "--inject-mismatch", stdout=out)
    assert "FAIL" in out.getvalue() and "difference 0.01" in out.getvalue()


def test_exceptions_rule_flags_the_mismatch() -> None:
    org = load_fixture(inject_mismatch=True)
    (finding,) = evaluate(org, "INVENTORY_GL_MISMATCH", now=NOW)
    rule = registry.get("INVENTORY_GL_MISMATCH")
    assert rule.default_severity == "critical"
    assert finding.subject_type == "ledger.Account"
    text = rule.explain(finding.details)
    assert "1200" in text and "0.01" in text
