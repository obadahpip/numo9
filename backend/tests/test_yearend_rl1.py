"""N-08-T16 — RL-1 data export (box mapping from the N-03 RL-1 fields; RQ file layout as data).

Acceptance: the export contains every Québec employee with boxes. Fixture: posted runs in 2026 for
two Québec employees (generated salary → A, commission type → M and A, group term life benefit → L
and A, QPP / second QPP / EI / QPIP / Québec tax from the statutory codes → B / B-1 / C / H / E,
bases → G / I) and an Ontario employee (not on the RL-1); a 2025 run and a run without a journal
are left out; a reversed run cancels out; the CSV carries the RQ field names in layout order.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.models import PayItemKind, PayRunItem
from numo9.tenancy.context import org_context
from numo9.yearend import rl1
from numo9.yearend.rl1 import rl1_export
from tests.payroll_item_helpers import system_types
from tests.payroll_run_helpers import chart_org, payroll_team
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = Decimal
E, S = PayItemKind.EARNING, PayItemKind.STATUTORY

LUC_ITEMS: list[tuple[str, str, str]] = [
    (E, "salary", "4000.00"),
    (S, "qpp", "250.00"),
    (S, "qpp2", "12.00"),
    (S, "ei", "52.40"),
    (S, "qpip", "19.76"),
    (S, "quebec_tax", "510.00"),
    (S, "income_tax", "290.00"),
]


def typed(org: Any, line: Any, code: str, amount: str) -> None:
    kind = system_types(org)[code]
    with org_context(org):
        PayRunItem(
            organisation=org,
            line=line,
            kind=PayItemKind.BENEFIT if kind.category == "taxable_benefit" else E,
            code=kind.code,
            item_type=kind,
            amount=D(amount),
            sort=50,
        ).save()


def posted(
    org: Any,
    team: dict[str, Any],
    lines: list[tuple[Any, list[tuple[str, str, str]], str]],
    pay_date: dt.date = dt.date(2026, 12, 18),
    typed_items: tuple[tuple[int, str, str], ...] = (),
) -> Any:
    """A posted bonus run: ``lines`` = [(worker, items, province)], ``typed_items`` = (line
    index, N-03 type code, amount)."""
    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.posting import post
    from numo9.payroll.runs import calculate
    from tests.payroll_run_helpers import line, run

    pay_run = run(
        org, None, run_type="bonus", pay_date=pay_date, period_start=pay_date, period_end=pay_date
    )
    made = [line(pay_run, who, items, province=province) for who, items, province in lines]
    for index, code, amount in typed_items:
        typed(org, made[index], code, amount)
    pay_run = calculate(pay_run, team["dana"])
    pay_run = approve(submit_for_approval(pay_run, team["dana"]), team["omar"])
    return post(pay_run, team["dana"]).run


@pytest.fixture
def ctx() -> dict[str, Any]:
    from numo9.payroll.glmap import find_account
    from numo9.payroll.models import GLPurpose, PayrollGLMap

    org = chart_org()
    team = payroll_team(org)
    with org_context(org):
        liability = find_account(org, GLPurpose.CPP_PAYABLE)
        for purpose in (
            GLPurpose.QPP_PAYABLE,
            GLPurpose.QPIP_PAYABLE,
            GLPurpose.QUEBEC_TAX_PAYABLE,
        ):
            PayrollGLMap(organisation=org, purpose=purpose, account=liability).save()
    qc = {"province_of_employment": "QC", "province": "QC"}
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc@example.ca",
        sin="130692544",
        employee_number="E-0002",
        address_line1="1 Rue Sainte-Catherine",
        city="Montréal",
        postal_code="H2X 1Z4",
        **qc,
    )
    ana = worker(org, legal_first_name="Ana", legal_last_name="Roy", email="ana@example.ca", **qc)
    maya = worker(org, sin="046454286")
    return {"org": org, "team": team, "luc": luc, "ana": ana, "maya": maya}


def build(ctx: dict[str, Any]) -> None:
    org, team = ctx["org"], ctx["team"]
    posted(
        org,
        team,
        [
            (ctx["luc"], LUC_ITEMS, "QC"),
            (ctx["ana"], [(E, "salary", "1000.00"), (S, "qpp", "60.00")], "QC"),
            (ctx["maya"], [(E, "salary", "3000.00"), (S, "cpp", "170.00")], "ON"),
        ],
        pay_date=dt.date(2026, 6, 30),
        typed_items=((0, "commission", "500.00"), (0, "group_term_life", "30.00")),
    )
    posted(org, team, [(ctx["luc"], [(E, "bonus_pay", "1000.00")], "QC")])


def test_export_contains_every_quebec_employee_with_boxes(ctx: dict[str, Any]) -> None:
    build(ctx)
    export = rl1_export(ctx["org"], 2026)
    assert [r.worker.legal_last_name for r in export.rows] == ["Roy", "Tremblay"]
    ana, luc = export.rows
    assert luc.boxes == {
        "A": D("5530.00"),
        "B": D("250.00"),
        "B-1": D("12.00"),
        "C": D("52.40"),
        "E": D("510.00"),
        "G": luc.boxes["G"],
        "H": D("19.76"),
        "I": luc.boxes["I"],
        "L": D("30.00"),
        "M": D("500.00"),
    }
    assert luc.boxes["G"] > 0 and luc.boxes["I"] > 0
    assert list(luc.boxes) == [b for b in rl1.box_order() if b in luc.boxes]
    assert ana.boxes["A"] == D("1000.00") and ana.boxes["B"] == D("60.00")
    assert export.totals()["A"] == D("6530.00")


def test_csv_and_json_follow_the_layout(ctx: dict[str, Any]) -> None:
    build(ctx)
    export = rl1_export(ctx["org"], 2026)
    rows = list(csv.reader(io.StringIO(export.csv())))
    header = rows[0]
    assert header[:3] == ["NoReferenceEmploye", "NAS", "NomFamille"]
    assert header[9:13] == [
        "A_RevenuEmploi",
        "B_CotisationRRQ",
        "B1_CotisationRRQSupplementaire",
        "C_CotisationAssEmploi",
    ]
    luc = rows[2]
    assert luc[:4] == ["E-0002", "130692544", "Tremblay", "Luc"]
    assert luc[header.index("A_RevenuEmploi")] == "5530.00"
    assert luc[header.index("D_CotisationRPA")] == ""
    data = export.as_json()
    assert data["tax_year"] == 2026 and data["layout_version"] == 1
    assert data["rows"][1]["boxes"]["E"] == "510.00"
    assert data["totals"]["B"] == "310.00"


def test_other_years_unposted_runs_and_reversals_are_left_out(ctx: dict[str, Any]) -> None:
    from numo9.payroll.reversal import reverse
    from tests.payroll_run_helpers import line, run

    org, team = ctx["org"], ctx["team"]
    posted(org, team, [(ctx["luc"], [(E, "bonus_pay", "800.00")], "QC")], dt.date(2025, 12, 19))
    day = dt.date(2026, 3, 13)
    draft = run(org, None, run_type="bonus", pay_date=day, period_start=day, period_end=day)
    line(draft, ctx["ana"], [(E, "salary", "999.00")], province="QC")
    reversed_run = posted(
        org, team, [(ctx["ana"], [(E, "bonus_pay", "700.00")], "QC")], dt.date(2026, 4, 10)
    )
    reverse(reversed_run, team["dana"], "Paid twice", date=dt.date(2026, 4, 17))
    assert rl1_export(org, 2026).rows == []
    assert [r.worker.legal_first_name for r in rl1_export(org, 2025).rows] == ["Luc"]


def test_box_titles_come_from_the_reference_table() -> None:
    assert rl1.box_title("A") == "Employment income"
    assert rl1.box_title("B-1", "fr-ca") == "Cotisation supplémentaire au RRQ"


def test_a_line_without_bases_is_named(ctx: dict[str, Any]) -> None:
    from numo9.payroll.models import PayRunLine

    build(ctx)
    with org_context(ctx["org"]):
        PayRunLine.objects.filter(worker=ctx["ana"]).update(bases={})
    export = rl1_export(ctx["org"], 2026)
    ana = export.rows[0]
    assert "G" not in ana.boxes and ana.boxes["A"] == D("1000.00")
    assert len(export.warnings) == 1 and export.warnings[0].startswith("Ana Roy — pay run 2026-")
