"""N-05-T07 — register ↔ payroll journal tie-out per GL account, run after posting; a failure
raises an alert (gap-29: register by liability = GL control balance).

Acceptance: register totals = posted payroll JE (integration + Hypothesis property over random
runs). Also: the check runs when a posting commits and is stored; per-department wage accounts and
an item's own account still tie; the reversal run ties; an item changed after posting (rounding
drift) fails the check — alert to owners / admins / payroll in the app, audit event, error log,
red alert on the register — and a rerun after the fix ties again.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.audit.models import AuditEvent
from numo9.ledger.models import Account, JournalLine
from numo9.notifications.models import Notification
from numo9.payroll import tieout
from numo9.payroll.models import GLPurpose, PayrollGLMap, PayrollTieOut, PayRunItem
from numo9.payroll.reversal import reverse
from numo9.reports.engine import registry
from numo9.reports.runner import report_body
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import ER, MAYA, D, E, S, add_line, new_run, posted, stub_org
from tests.people_helpers import department, worker

pytestmark = pytest.mark.django_db
DEC_11 = dt.date(2026, 12, 11)


@pytest.fixture
def ctx() -> dict[str, Any]:
    from numo9.rbac.models import ApprovalLimit

    org = stub_org()
    team = payroll_team(org)
    with org_context(org):  # random property runs can be large
        ApprovalLimit.objects.filter(user=team["omar"]).update(max_amount=Decimal("5000000"))
    maya = worker(org, status="active")
    luc = worker(org, legal_first_name="Luc", legal_last_name="Roy", email="l@x.ca")
    return {"org": org, "team": team, "maya": maya, "luc": luc, **team}


def gl_balance(org: Any, code: str) -> Decimal:
    """The account's GL balance (debit − credit) over every posted journal of the org."""
    with org_context(org):
        sums = JournalLine.objects.filter(account__code=code).values_list("debit", "credit")
        return sum((Decimal(d) - Decimal(c) for d, c in sums), Decimal("0.00"))


@pytest.mark.gap("gap-29")
def test_register_by_liability_equals_the_gl_control_balance_after_posting(
    ctx: dict[str, Any], sent: list[Any]
) -> None:
    org = ctx["org"]
    ops = department(org, "OPS", "Operations")
    pay_run = new_run(org, DEC_11, run_type="correction")
    add_line(pay_run, ctx["maya"], MAYA, department=ops)
    add_line(pay_run, ctx["luc"], MAYA)
    pay_run = posted(pay_run, ctx["team"])  # the check runs when the posting commits
    with org_context(org):
        stored = PayrollTieOut.objects.get(run=pay_run)
    assert stored.status == "ok" and stored.journal_id == pay_run.journal_id
    assert stored.difference == 0 and stored.checked_by is None
    by_code = {row["code"]: row for row in stored.rows}
    # liabilities = the GL control balances (credits are negative: debit − credit)
    for code, expected in (
        ("2210", "-590.44"),  # CPP: 2 × (147.61 + 147.61)
        ("2220", "-204.62"),  # EI: 2 × (42.63 + 59.68)
        ("2230", "-765.14"),  # income tax: 2 × (254.17 + 128.40)
        ("2290", "-300.00"),  # RRSP
        ("2200", "-3785.14"),  # net pay clearing: 2 × 1,892.57
    ):
        assert by_code[code]["register"] == by_code[code]["journal"] == expected, code
        assert gl_balance(org, code) == Decimal(expected)
    assert by_code["6300"]["register"] == "5645.34"  # 2 × (2,615.38 + 207.29)
    assert sum(Decimal(row["register"]) for row in stored.rows) == 0  # balanced
    body = report_body(org, registry.get("payroll_register"), {"run": pay_run.number}, today=DEC_11)
    assert body["alerts"] == []


def test_department_wage_accounts_and_item_accounts_still_tie(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    ops = department(org, "OPS", "Operations")
    with org_context(org):
        wages_ops = Account.objects.get(code="6300")
        other = Account(
            organisation=org,
            code="6395",
            name_i18n={"en-ca": "Wages — operations"},
            type="expense",
            subtype="operating_expense",
        )
        other.save()
        PayrollGLMap(
            organisation=org, purpose=GLPurpose.GROSS_WAGES, department=ops, account=other
        ).save()
    pay_run = new_run(org, DEC_11, run_type="correction")
    add_line(pay_run, ctx["maya"], MAYA, department=ops)
    line = add_line(pay_run, ctx["luc"], [(E, "salary", "1000.00"), (D, "union_dues", "11.00")])
    with org_context(org):
        PayRunItem.objects.filter(line=line, code="union_dues").update(account=wages_ops)
    pay_run = posted(pay_run, ctx["team"])
    result = tieout.check(pay_run)
    assert result.ok, [row.as_dict() for row in result.failing]
    codes = {row.code for row in result.rows}
    assert {"6300", "6395"} <= codes


def test_an_item_changed_after_posting_fails_the_check_and_raises_the_alert(
    ctx: dict[str, Any], sent: list[Any]
) -> None:
    org, team = ctx["org"], ctx["team"]
    pay_run = new_run(org, DEC_11, run_type="correction")
    line = add_line(pay_run, ctx["maya"], MAYA)
    pay_run = posted(pay_run, team)
    with org_context(org):
        assert PayrollTieOut.objects.get(run=pay_run).status == "ok"
        # rounding drift: the line's CPP is changed after the journal was posted
        PayRunItem.objects.filter(line=line, code="cpp").update(amount=Decimal("147.62"))
        line.recompute()
        line.save()
    stored = tieout.run_check(pay_run, team["omar"])
    assert stored.status == "failed" and stored.difference == Decimal("0.01")
    failing = {row["code"]: row for row in stored.rows if Decimal(row["difference"])}
    assert set(failing) == {"2210", "2200"}
    assert (failing["2210"]["register"], failing["2210"]["journal"]) == ("-295.23", "-295.22")
    with org_context(org):
        alerted = {n.recipient for n in Notification.objects.filter(category="system")}
        event = AuditEvent.objects.get(action="payroll.payrun.tieout_failed")
    assert alerted == {team["dana"], team["omar"], team["sam"], team["noor"]}
    assert {a["code"] for a in event.meta["accounts"]} == {"2210", "2200"}
    body = report_body(org, registry.get("payroll_register"), {"run": pay_run.number}, today=DEC_11)
    assert [a["code"] for a in body["alerts"]] == ["payroll.register.tieout_failed"]
    assert body["alerts"][0]["level"] == "error" and "2210" in body["alerts"][0]["message"]
    # fixed → the rerun ties and the alert goes away
    with org_context(org):
        PayRunItem.objects.filter(line=line, code="cpp").update(amount=Decimal("147.61"))
        line.recompute()
        line.save()
    assert tieout.run_check(pay_run).status == "ok"
    body = report_body(org, registry.get("payroll_register"), {"run": pay_run.number}, today=DEC_11)
    assert body["alerts"] == []


def test_the_reversal_run_ties_too(ctx: dict[str, Any]) -> None:
    pay_run = new_run(ctx["org"], DEC_11, run_type="correction")
    add_line(pay_run, ctx["maya"], MAYA)
    pay_run = posted(pay_run, ctx["team"])
    reversal = reverse(pay_run, ctx["dana"], "Paid to the wrong employee")
    result = tieout.check(reversal)
    assert result.ok and any(row.register for row in result.rows)


amount = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("9999.99"), places=2)


@settings(
    max_examples=8,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    lines=st.lists(
        st.tuples(amount, amount, amount, amount, amount, amount), min_size=1, max_size=3
    )
)
def test_property_register_totals_equal_the_posted_journal(
    ctx: dict[str, Any], lines: list[tuple[Decimal, ...]]
) -> None:
    org = ctx["org"]
    people = [ctx["maya"], ctx["luc"], worker(org, email=f"p{len(lines)}{id(lines)}@x.ca")]
    pay_run = new_run(org, DEC_11, run_type="correction")
    for person, (salary, bonus, cpp, tax, dues, employer) in zip(people, lines, strict=False):
        cpp = min(cpp, salary)  # keep the net positive
        tax = min(tax, salary - cpp)
        dues = min(dues, salary + bonus - cpp - tax)
        add_line(
            pay_run,
            person,
            [
                (E, "salary", f"{salary}"),
                (E, "bonus", f"{bonus}"),
                (S, "cpp", f"{cpp}"),
                (S, "income_tax", f"{tax}"),
                (D, "union_dues", f"{dues}"),
                (ER, "cpp_employer", f"{employer}"),
            ],
        )
    pay_run = posted(pay_run, ctx["team"])
    result = tieout.check(pay_run)
    assert result.ok, [row.as_dict() for row in result.failing]
    register = tieout.register_by_account(pay_run)
    assert sum(register.values()) == 0
    journal = tieout.journal_by_account(pay_run)
    assert {k: v for k, v in register.items() if v} == {k: v for k, v in journal.items() if v}
