"""N-07-T05 — ``Remittance`` and its aggregation from posted pay runs by pay date.

Acceptance: amount = Σ liabilities (integration: runs posted through the N-02 posting service,
the remittance equals the credits to the CPP / EI / income tax control accounts of their
journals). Also: refreshed on commit when a run is posted; an off-cycle run adds to its period;
a reversal nets out and leaves the employee count to the runs still standing; a January pay date
goes to January; no profile → no remittance; accelerated threshold 1 period and due date; Québec
amounts kept apart (N-07-T06 seam); a run posted after payment recalculates with the flag and an
audit event; refresh is idempotent; drafts don't count; DB checks; RLS.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from freezegun import freeze_time

from numo9.audit.models import AuditEvent
from numo9.ledger.models import Account, JournalLine
from numo9.payroll.models import GLPurpose, PayItemKind, PayrollGLMap, PayRun
from numo9.payroll.posting import post
from numo9.payroll.reversal import reverse
from numo9.remittances.aggregation import figures, refresh, refresh_all
from numo9.remittances.models import Remittance
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import posted_run, profile

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2026-12-06 15:00:00", tick=True):  # statuses depend on "today"
        yield


D = dt.date
S, E = PayItemKind.STATUTORY, PayItemKind.EMPLOYER
LIABILITIES = ("2210", "2220", "2230")  # CPP payable, EI payable, income tax withheld


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    return {"org": org, "team": team, "run": approved_run(org, team)}


def remittances(org: Any) -> list[Remittance]:
    with org_context(org):
        return list(Remittance.objects.order_by("period_start"))


def liability_credits(runs: list[PayRun]) -> Decimal:
    """Σ (credit − debit) on the CPP / EI / income tax accounts of the runs' journals."""
    org = runs[0].organisation
    with org_context(org):
        rows = JournalLine.objects.filter(
            entry_id__in=[r.journal_id for r in runs], account__code__in=LIABILITIES
        ).values_list("credit", "debit")
        return sum((Decimal(c) - Decimal(d) for c, d in rows), Decimal("0.00"))


def worker_of(pay_run: PayRun, last_name: str) -> Any:
    with org_context(pay_run.organisation):
        return pay_run.lines.get(worker__legal_last_name=last_name).worker


def test_posting_refreshes_the_period_and_amount_equals_liabilities(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    org, team = ctx["org"], ctx["team"]
    profile(org, "regular")
    with django_capture_on_commit_callbacks(execute=True):
        pay_run = post(ctx["run"], team["dana"]).run
    [rem] = remittances(org)
    assert (rem.period_start, rem.period_end) == (D(2026, 12, 1), D(2026, 12, 31))
    assert (rem.nominal_due_date, rem.due_date, rem.holidays_checked) == (
        D(2027, 1, 15),
        D(2027, 1, 15),
        True,
    )
    assert (rem.agency, rem.remitter_type, rem.status) == ("cra", "regular", "open")
    assert rem.registration.number == "123456782RP0001"
    assert [
        f"{getattr(rem, f):.2f}"
        for f in (
            "cpp_employee",
            "cpp_employer",
            "cpp2_employee",
            "cpp2_employer",
            "ei_employee",
            "ei_employer",
            "income_tax",
        )
    ] == ["286.54", "286.54", "0.00", "0.00", "85.26", "119.36", "764.20"]
    assert rem.amount == Decimal("1541.90") == liability_credits([pay_run])
    assert (rem.gross_payroll, rem.employee_count, rem.run_count) == (Decimal("6173.07"), 2, 1)
    assert rem.rq_amount == Decimal("0.00") and rem.calculated_at is not None
    assert str(rem) == "Remittance 2026-12-01 – 2026-12-31"


def test_off_cycle_reversal_and_next_month(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    org, team = ctx["org"], ctx["team"]
    profile(org, "regular")
    with django_capture_on_commit_callbacks(execute=True):
        regular = post(ctx["run"], team["dana"]).run
    maya = worker_of(regular, "Chen")
    bonus_items = [
        (PayItemKind.EARNING, "bonus", "1000.00"),
        (S, "cpp", "59.50"),
        (S, "ei", "16.30"),
        (S, "income_tax", "250.00"),
        (E, "cpp_employer", "59.50"),
        (E, "ei_employer", "22.82"),
    ]
    with django_capture_on_commit_callbacks(execute=True):
        bonus = posted_run(org, team, [(maya, bonus_items)])
    [rem] = remittances(org)
    assert rem.amount == Decimal("1950.02") == liability_credits([regular, bonus])
    assert (rem.run_count, rem.employee_count) == (2, 2)  # the last regular pay period
    assert rem.gross_payroll == Decimal("7173.07")
    with django_capture_on_commit_callbacks(execute=True):
        reversal = reverse(regular, team["omar"], "Wrong hours for both employees")
    [rem] = remittances(org)
    regular.refresh_from_db()
    assert rem.amount == Decimal("408.12") == liability_credits([regular, bonus, reversal])
    assert (rem.run_count, rem.employee_count) == (3, 1)  # only the bonus run still stands
    with django_capture_on_commit_callbacks(execute=True):
        posted_run(org, team, [(maya, bonus_items)], pay_date=D(2027, 1, 8))
    december, january = remittances(org)
    assert december.amount == Decimal("408.12")
    assert (january.period_start, january.due_date, january.amount) == (
        D(2027, 1, 1),
        D(2027, 2, 15),
        Decimal("408.12"),
    )


def test_no_profile_no_remittance_and_accelerated_periods(ctx: dict[str, Any]) -> None:
    org, team = ctx["org"], ctx["team"]
    pay_run = post(ctx["run"], team["dana"]).run
    assert refresh(org, pay_run.pay_date) is None and remittances(org) == []
    profile(org, "accelerated_1")
    rem = refresh(org, pay_run.pay_date)
    assert rem is not None
    assert (rem.period_start, rem.period_end, rem.nominal_due_date, rem.due_date) == (
        D(2026, 12, 1),
        D(2026, 12, 15),
        D(2026, 12, 25),
        D(2026, 12, 29),
    )
    assert refresh(org, D(2026, 12, 20)).amount == Decimal("0.00")  # type: ignore[union-attr]
    assert len(remittances(org)) == 2


def test_quebec_amounts_are_kept_apart(ctx: dict[str, Any]) -> None:
    org, team = ctx["org"], ctx["team"]
    profile(org, "regular")
    with org_context(org):
        liability = Account.objects.get(code="2230")
        for purpose in (
            GLPurpose.QPP_PAYABLE,
            GLPurpose.QPIP_PAYABLE,
            GLPurpose.QUEBEC_TAX_PAYABLE,
        ):
            PayrollGLMap(organisation=org, purpose=purpose, account=liability).save()
    maya = worker_of(ctx["run"], "Chen")
    posted_run(
        org,
        team,
        [
            (
                maya,
                [
                    (PayItemKind.EARNING, "bonus", "1000.00"),
                    (S, "qpp", "63.00"),
                    (S, "qpip", "4.30"),
                    (S, "quebec_tax", "150.00"),
                    (S, "ei", "13.00"),
                    (S, "income_tax", "100.00"),
                    (E, "qpp_employer", "63.00"),
                    (E, "qpip_employer", "6.02"),
                    (E, "ei_employer", "18.20"),
                ],
            )
        ],
    )
    rem = refresh(org, D(2026, 12, 18))
    assert rem is not None
    assert (rem.ei_employee, rem.ei_employer, rem.income_tax) == (
        Decimal("13.00"),
        Decimal("18.20"),
        Decimal("100.00"),
    )
    assert rem.amount == Decimal("131.20") and rem.rq_amount == Decimal("286.32")


def test_recalculated_after_payment_is_flagged_and_audited(ctx: dict[str, Any]) -> None:
    org, team = ctx["org"], ctx["team"]
    profile(org, "regular")
    regular = post(ctx["run"], team["dana"]).run
    rem = refresh(org, PAY_DATE)
    assert rem is not None and not rem.recalculated_after_payment
    with org_context(org):
        Remittance.objects.filter(pk=rem.pk).update(paid_amount=rem.amount)  # paid (T09 later)
    again = refresh(org, PAY_DATE)
    assert again is not None and not again.recalculated_after_payment  # same amount: no flag
    maya = worker_of(regular, "Chen")
    posted_run(
        org, team, [(maya, [(PayItemKind.EARNING, "bonus", "500.00"), (S, "income_tax", "120.00")])]
    )
    rem = refresh(org, PAY_DATE, user=team["dana"])
    assert rem is not None and rem.recalculated_after_payment
    assert (rem.amount, rem.balance) == (Decimal("1661.90"), Decimal("120.00"))
    with org_context(org):
        event = AuditEvent.objects.get(action="remittances.remittance.recalculated")
    assert event.changes == {"amount": ["1541.90", "1661.90"]}
    assert event.actor_user == team["dana"] and event.meta["paid"] == "1541.90"
    assert event.meta["runs"] == ["2026-01", "2026-02"]


def test_refresh_is_idempotent_and_drafts_do_not_count(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    org, team = ctx["org"], ctx["team"]
    profile(org, "regular")
    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        ctx["run"].note = "touched"
        with org_context(org):
            ctx["run"].save()  # approved, no journal: nothing to refresh
    assert callbacks == [] and remittances(org) == []
    assert figures(org, D(2026, 12, 1), D(2026, 12, 31)).amount == Decimal("0.00")
    post(ctx["run"], team["dana"])
    first = refresh(org, PAY_DATE)
    second = refresh(org, PAY_DATE)
    assert first is not None and second is not None and first.pk == second.pk
    assert second.amount == first.amount and len(remittances(org)) == 1
    assert refresh_all(org) == 1


def test_database_checks_and_rls(ctx: dict[str, Any]) -> None:
    assert rls_flags("remittances_remittance") == (True, True)
    org = ctx["org"]
    owner = profile(org, "regular")
    base: dict[str, Any] = {
        "organisation": org,
        "profile": owner,
        "registration": owner.registration,
        "remitter_type": "regular",
        "period_start": D(2026, 11, 1),
        "period_end": D(2026, 11, 30),
        "nominal_due_date": D(2026, 12, 15),
        "due_date": D(2026, 12, 15),
    }
    with org_context(org):
        Remittance.objects.create(**base)
        for bad in (
            {},  # second remittance for the period
            {"period_start": D(2026, 10, 1), "agency": "irs"},
            {"period_start": D(2026, 10, 1), "status": "late"},
            {"period_start": D(2026, 10, 1), "remitter_type": "weekly"},
            {"period_start": D(2026, 12, 1)},  # ends before it starts
            {"period_start": D(2026, 10, 1), "due_date": D(2026, 12, 14)},
            {"period_start": D(2026, 10, 1), "nominal_due_date": D(2026, 11, 30)},
            {"period_start": D(2026, 10, 1), "paid_amount": Decimal("-1.00")},
        ):
            with pytest.raises(IntegrityError), transaction.atomic():
                Remittance.objects.create(**{**base, **bad})
