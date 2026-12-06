"""N-08-T24 — Sheets template "T4 Summary vs GL reconciliation" (L-03 working papers).

Acceptance: ties to the GL on a fixture — a posted December 2026 pay run (Maya and Omar: gross
wages to 6300, CPP / EI / income tax to their payable accounts) and the T4 slips of the year; the
template instantiated for 2026 shows box 14 = the wages expense (difference 0) and deductions
reported − remittances − liability movement = 0; with remittances from the N-07 seam and a payment
journal the check still ties. Also: the template is a built-in of the gallery, a liability account
shared by two purposes is counted once, the placeholders.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger.models import Account
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.payroll.glmap import find_account
from numo9.payroll.models import GLPurpose
from numo9.payroll.posting import post
from numo9.sheets.builtin_templates import ensure_builtin_templates
from numo9.sheets.instantiate import instantiate
from numo9.sheets.models import CellData, SheetTemplate
from numo9.tenancy.context import org_context
from numo9.yearend import summaries
from numo9.yearend.models import SlipType
from numo9.yearend.reconciliation import TEMPLATE_KEY, payroll_liability
from numo9.yearend.summaries import save_summary
from tests.ledger_helpers import post_for_test
from tests.payroll_run_helpers import approved_run, chart_org, payroll_team
from tests.yearend_helpers import slip, slip_year

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 1, 1), dt.date(2026, 12, 31)
#: approved_run: per line cpp 143.27, ei 42.63, tax 382.10, employer cpp 143.27, ei 59.68.
MAYA = {"14": "2615.38", "16": "143.27", "18": "42.63", "22": "382.10"}
OMAR = {"14": "3557.69", "16": "143.27", "18": "42.63", "22": "382.10"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    run = post(approved_run(org, team), team["dana"]).run
    year = slip_year(org)
    with org_context(org):
        lines = {line.worker.legal_first_name: line for line in run.lines.select_related("worker")}
    assert lines["Maya"].gross == D("2615.38") and lines["Omar"].gross == D("3557.69")
    slip(year, slip_type=SlipType.T4, worker=lines["Maya"].worker, province="ON", boxes=MAYA)
    slip(year, slip_type=SlipType.T4, worker=lines["Omar"].worker, province="ON", boxes=OMAR)
    summary = save_summary(year, SlipType.T4)
    with org_context(org):
        summary.totals = {**summary.totals, "employer_cpp": "286.54", "employer_ei": "119.36"}
        summary.save()
    ensure_builtin_templates()
    return {"org": org, "team": team, "year": year}


def values(org: Any) -> dict[str, Any]:
    version = SheetTemplate.objects.get(scope="builtin", key=TEMPLATE_KEY).current
    assert version is not None
    with org_context(org):
        made = instantiate(version, org, period_start=START, period_end=END)
        assert made.unresolved == [], made.unresolved
        data = CellData.objects.get(worksheet=made.workbook.live_sheets().first())
    return {k: (c.get("v") if isinstance(c, dict) else c) for k, c in data.cells.items()}


def money(value: Any) -> Decimal:
    return D(str(value)).quantize(D("0.01"))


def test_ties_to_the_gl(ctx: dict[str, Any]) -> None:
    v = values(ctx["org"])
    assert money(v["B6"]) == D("6173.07")  # box 14
    # employer contributions are unmapped: they post to the wages account and are taken out
    assert money(v["B7"]) == D("6578.97") and money(v["B8"]) == D("405.90")
    assert v["B9"] == 0
    assert money(v["B17"]) == D("1541.90")  # 286.54 + 85.26 + 764.20 + 286.54 + 119.36
    assert money(v["B19"]) + money(v["B20"]) + money(v["B21"]) == D("1541.90")
    assert money(v["B22"]) == D("0.00")
    assert v["B23"] == 0
    with org_context(ctx["org"]):
        wages = find_account(ctx["org"], GLPurpose.GROSS_WAGES)
    assert wages is not None and str(wages.code) in str(v["A7"])


def test_still_ties_after_a_remittance(ctx: dict[str, Any], monkeypatch: Any) -> None:
    org = ctx["org"]
    with org_context(org):
        bank = Account.objects.filter(is_bank=True).order_by("code").first()
        cpp = find_account(org, GLPurpose.CPP_PAYABLE)
        assert bank is not None and cpp is not None
        post_for_test(
            JournalSpec(
                date=dt.date(2026, 12, 15),
                lines=(
                    LineSpec(cpp, debit=D("573.08"), credit=D("0")),
                    LineSpec(bank, debit=D("0"), credit=D("573.08")),
                ),
            )
        )
    monkeypatch.setitem(summaries.REMITTANCE_PROVIDERS, SlipType.T4, lambda o, y: D("573.08"))
    v = values(org)
    assert money(v["B22"]) == D("573.08")
    assert money(v["B19"]) + money(v["B20"]) + money(v["B21"]) == D("968.82")
    assert v["B23"] == 0


def test_shared_liability_account_counts_once_and_gallery(ctx: dict[str, Any]) -> None:
    from types import SimpleNamespace

    from numo9.payroll.models import PayrollGLMap

    org = ctx["org"]
    with org_context(org):
        cpp = find_account(org, GLPurpose.CPP_PAYABLE)
        PayrollGLMap(organisation=org, purpose=GLPurpose.EI_PAYABLE, account=cpp).save()
    params = SimpleNamespace(organisation=org)
    assert payroll_liability(params, "cpp_payable") == str(cpp.code)  # type: ignore[union-attr]
    assert payroll_liability(params, "ei_payable") == "~:~"
    v = values(org)
    # the shared account is read once (CPP line); the EI line is empty instead of double-counting
    assert money(v["B20"]) == D("0.00") and money(v["B19"]) == D("573.08")
    template = SheetTemplate.objects.get(scope="builtin", key=TEMPLATE_KEY)
    assert template.name == "T4 Summary vs GL reconciliation" and template.category == "other"
