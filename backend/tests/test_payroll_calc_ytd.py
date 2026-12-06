"""N-04-T03 — YTD accumulator per worker, employer and tax year.

Acceptance (unit + property): YTD = the sum of the posted lines. Also: voided runs and their
reversals, drafts, discarded runs, other workers, other organisations and the previous tax year
stay out; runs in progress paid earlier count (``pending_lines``), later ones don't; the run being
calculated is never counted; the RP account in force is recorded; lines without stored bases;
``plus``; ``assemble`` fills the YTD.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.payroll.models import PayItemKind, PayRun, PayRunItem, PayRunLine
from numo9.payroll.statutory.dto import YTD
from numo9.payroll.statutory.ytd import line_amounts, plus, ytd_for
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import chart_org, run
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = Decimal
PAY = dt.date(2026, 6, 12)


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def paid(
    org: Organisation,
    person: Any,
    pay_date: dt.date,
    status: str = "posted",
    *,
    gross: str = "2000.00",
    cpp: str = "110.99",
    ei: str = "32.60",
    tax: str = "250.00",
    bases: bool = True,
    run_type: str = "bonus",
    reverses: PayRun | None = None,
) -> PayRunLine:
    """A run on ``pay_date`` with one line for ``person`` (bases + statutory items), then moved to
    ``status`` directly (the tests are about what is summed, not the workflow)."""
    pay_run = run(
        org,
        None,
        run_type=run_type,
        pay_date=pay_date,
        period_start=pay_date,
        period_end=pay_date,
        reverses=reverses,
    )
    with org_context(org):
        line: PayRunLine = PayRunLine.objects.create(
            organisation=org,
            run=pay_run,
            worker=person,
            province="ON",
            bases=(
                {
                    "pensionable": gross,
                    "insurable": gross,
                    "qpip_insurable": "0.00",
                    "taxable_federal": gross,
                    "taxable_provincial": gross,
                }
                if bases
                else {}
            ),
        )
        for kind, code, amount in (
            (PayItemKind.EARNING, "salary", gross),
            (PayItemKind.STATUTORY, "cpp", cpp),
            (PayItemKind.STATUTORY, "ei", ei),
            (PayItemKind.STATUTORY, "federal_tax", tax),
            (PayItemKind.EMPLOYER, "cpp_employer", cpp),
            (PayItemKind.EMPLOYER, "ei_employer", str((D(ei) * D("1.4")).quantize(D("0.01")))),
        ):
            PayRunItem.objects.create(
                organisation=org, line=line, kind=kind, code=code, amount=D(amount)
            )
        line.recompute()
        line.save()
        moved: dict[str, Any] = {"status": status}
        if status in ("posted", "paid"):
            moved["journal"] = journal(pay_run)
        PayRun.objects.filter(pk=pay_run.pk).update(**moved)
        pay_run.refresh_from_db()
        return line


def journal(pay_run: PayRun) -> Any:
    """A real payroll journal for the run (posted runs must have one)."""
    from numo9.ledger.services import post_journal
    from numo9.orgsettings.models import LockModule
    from numo9.payroll.posting import CALLER, build_spec

    return post_journal(
        build_spec(pay_run),
        organisation=pay_run.organisation,
        module=LockModule.PAYROLL,
        caller=CALLER,
    )


def test_ytd_is_the_sum_of_posted_lines(org: Organisation) -> None:
    maya = worker(org)
    paid(org, maya, dt.date(2026, 1, 16))
    paid(org, maya, dt.date(2026, 1, 30), "paid", gross="3000.00", cpp="170.49", ei="48.90")
    with org_context(org):
        found = ytd_for(maya, org, PAY)
    assert found.tax_year == 2026 and found.employer == org.pk and found.lines == 2
    assert (found.pensionable, found.insurable, found.taxable_federal) == (
        D("5000.00"),
        D("5000.00"),
        D("5000.00"),
    )
    assert (found.cpp, found.ei, found.federal_tax) == (D("281.48"), D("81.50"), D("500.00"))
    assert (found.cpp_employer, found.ei_employer) == (D("281.48"), D("114.10"))
    assert found.pending_lines == 0 and found.cpp2 == 0 and found.qpp == 0


def test_voided_reversal_draft_discarded_and_others_stay_out(org: Organisation) -> None:
    maya = worker(org)
    luc = worker(org, legal_first_name="Luc", email="luc@mapleandpine.ca")
    other_org = chart_org("Other Co.")
    paid(org, maya, dt.date(2026, 1, 16))  # counts
    voided = paid(org, maya, dt.date(2026, 1, 30), "voided")
    paid(org, maya, dt.date(2026, 1, 30), "posted", run_type="reversal", reverses=voided.run)
    paid(org, maya, dt.date(2026, 2, 13), "draft")
    discarded = paid(org, maya, dt.date(2026, 2, 27))
    PayRun._base_manager.filter(pk=discarded.run_id).update(
        deleted_at=dt.datetime(2026, 3, 1, tzinfo=dt.UTC)
    )
    paid(org, luc, dt.date(2026, 2, 13))
    paid(org, maya, dt.date(2025, 12, 19))  # last tax year
    paid(org, maya, dt.date(2026, 7, 10))  # after the pay date
    paid(other_org, worker(other_org, email="m@other.ca"), dt.date(2026, 2, 13))
    with org_context(org):
        found = ytd_for(maya, org, PAY)
    assert found.lines == 1 and found.pensionable == D("2000.00") and found.cpp == D("110.99")


def test_runs_in_progress_paid_earlier_count_and_this_run_never(org: Organisation) -> None:
    maya = worker(org)
    paid(org, maya, dt.date(2026, 1, 16))
    paid(org, maya, dt.date(2026, 5, 29), "approved")  # in progress, earlier: counts
    current = paid(org, maya, PAY, "calculated")
    paid(org, maya, PAY, "calculated", gross="999.00")  # created after the current run
    with org_context(org):
        found = ytd_for(maya, org, PAY, before=current.run)
        posted_only = ytd_for(maya, org, PAY, before=current.run, include_pending=False)
    assert (found.lines, found.pending_lines, found.pensionable) == (2, 1, D("4000.00"))
    assert (posted_only.lines, posted_only.pending_lines) == (1, 0)


def test_payroll_account_in_force_is_recorded(org: Organisation) -> None:
    from numo9.orgsettings.models import TaxRegistration

    with org_context(org):
        TaxRegistration.objects.create(
            organisation=org,
            type="rp",
            number="123456782RP0001",
            effective_from=dt.date(2020, 1, 1),
        )
        found = ytd_for(worker(org), org, PAY)
    assert "RP" in found.payroll_account and "0001" in found.payroll_account


def test_line_without_stored_bases_uses_its_items(org: Organisation) -> None:
    maya = worker(org)
    line = paid(org, maya, dt.date(2026, 1, 16), bases=False)
    with org_context(org):
        found = ytd_for(maya, org, PAY)
        amounts = line_amounts(line)
    # Generated items without a type: the salary code's default treatment (pensionable…).
    assert found.pensionable == amounts["pensionable"]
    assert found.cpp == D("110.99")


def test_plus_adds_this_period(org: Organisation) -> None:
    maya = worker(org)
    paid(org, maya, dt.date(2026, 1, 16))
    current = paid(org, maya, PAY, "calculated", gross="1000.00", cpp="51.49")
    with org_context(org):
        before = ytd_for(maya, org, PAY, before=current.run)
        after = plus(before, [current])
    assert (after.lines, after.pensionable, after.cpp) == (2, D("3000.00"), D("162.48"))


def test_assemble_fills_the_ytd(org: Organisation) -> None:
    import io

    from django.core.management import call_command

    from numo9.payroll import constants as constants_module
    from numo9.payroll.statutory.inputs import assemble
    from tests.payroll_run_helpers import schedule, worker_pay

    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    maya = worker(org)
    worker_pay(org, maya, schedule(org))
    paid(org, maya, dt.date(2026, 1, 16))
    current = paid(org, maya, PAY, "draft")
    with org_context(org):
        found = assemble(current.run, current)
    assert found.ytd.lines == 1 and found.ytd.cpp == D("110.99")


# ---- property: YTD = Σ posted lines -------------------------------------------------------------

STATUSES = st.sampled_from(["draft", "calculated", "posted", "paid", "voided"])
AMOUNTS = st.decimals(min_value=D("0.00"), max_value=D("9000.00"), places=2)
RUNS = st.lists(
    st.tuples(st.integers(min_value=1, max_value=360), STATUSES, AMOUNTS), min_size=1, max_size=6
)


@settings(
    max_examples=20, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(runs=RUNS)
def test_property_ytd_equals_sum_of_posted_lines(
    org: Organisation, runs: list[tuple[int, str, Decimal]]
) -> None:
    with transaction.atomic():
        person = worker(org)
        expected = YTD()
        lines: list[PayRunLine] = []
        for day, status, gross in runs:
            pay_date = dt.date(2026, 1, 1) + dt.timedelta(days=day - 1)
            cpp = str((gross * D("0.0595")).quantize(D("0.01")))
            line = paid(org, person, pay_date, status, gross=str(gross), cpp=cpp)
            if status in ("posted", "paid") and pay_date <= dt.date(2026, 12, 31):
                lines.append(line)
        with org_context(org):
            found = ytd_for(person, org, dt.date(2026, 12, 31), include_pending=False)
            expected = plus(YTD(tax_year=2026, employer=org.pk), lines)
        assert found.lines == len(lines)
        for name in ("pensionable", "insurable", "taxable_federal", "cpp", "ei", "federal_tax"):
            assert getattr(found, name) == getattr(expected, name)
        assert found.pensionable == sum(
            (D(str(g)) for _d, s, g in runs if s in ("posted", "paid")), D(0)
        )
        transaction.set_rollback(True)
