"""J-01-T06 — status rules: a completed project refuses new cost and time with the reopen hint.

Acceptance: posting a cost line to a completed project is refused (``projects.project.completed``)
with a message that names the project and says to reopen it; reopened, it posts. A completed
project still takes revenue (the final invoice); an archived one takes nothing; on hold takes
everything; reversals of earlier postings go through. Documents follow the same rule.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger.models import LedgerError
from numo9.ledger.services import post_journal, reverse
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.projects.models import Project, ProjectStatus
from numo9.projects.rules import ProjectClosed, assert_accepts_cost
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account
from tests.project_helpers import project

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 11, 4)


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    with org_context(org):
        books = {
            "org": org,
            "bank": account(org, "1000", "Chequing", subtype="bank"),
            "ar": account(org, "1200", "Receivables", subtype="current_asset"),
            "sales": account(org, "4000", "Sales", subtype="revenue"),
            "materials": account(org, "5100", "Job materials"),
        }
    books["fit"] = project(org, "FIT-07", "Store fit-out")
    return books


def set_status(target: Project, status: str) -> None:
    with org_context(target.organisation):
        target.status = status
        target.save()


def cost(books: dict[str, Any], amount: str = "100.00") -> JournalSpec:
    return JournalSpec(
        date=DAY,
        lines=(
            LineSpec(books["materials"], debit=D(amount), project=books["fit"]),
            LineSpec(books["bank"], credit=D(amount)),
        ),
    )


def revenue(books: dict[str, Any]) -> JournalSpec:
    return JournalSpec(
        date=DAY,
        lines=(
            LineSpec(books["ar"], debit=D("500.00")),
            LineSpec(books["sales"], credit=D("500.00"), project=books["fit"]),
        ),
    )


def test_a_cost_on_a_completed_project_is_refused_with_the_reopen_hint(
    books: dict[str, Any],
) -> None:
    set_status(books["fit"], ProjectStatus.COMPLETED)
    with org_context(books["org"]), pytest.raises(ProjectClosed) as refused:
        post_journal(cost(books))
    assert [e.code for e in refused.value.error_list] == ["projects.project.completed"]
    message = str(refused.value)
    assert "Line 1: FIT-07 is completed, so it doesn't take new costs or time." in message
    assert "Reopen the project (status: Active)" in message
    set_status(books["fit"], ProjectStatus.ACTIVE)  # reopened
    with org_context(books["org"]):
        assert post_journal(cost(books)).number


def test_a_completed_project_still_takes_its_final_invoice(books: dict[str, Any]) -> None:
    set_status(books["fit"], ProjectStatus.COMPLETED)
    with org_context(books["org"]):
        assert post_journal(revenue(books)).number


def test_an_archived_project_takes_nothing(books: dict[str, Any]) -> None:
    set_status(books["fit"], ProjectStatus.ARCHIVED)
    with org_context(books["org"]):
        for spec in (cost(books), revenue(books)):
            with pytest.raises(ProjectClosed) as refused:
                post_journal(spec)
            assert refused.value.error_list[0].code == "projects.project.archived"


def test_on_hold_takes_everything(books: dict[str, Any]) -> None:
    set_status(books["fit"], ProjectStatus.ON_HOLD)
    with org_context(books["org"]):
        assert post_journal(cost(books)).number and post_journal(revenue(books)).number


def test_reversing_an_earlier_cost_goes_through(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        entry = post_journal(cost(books))
    set_status(books["fit"], ProjectStatus.COMPLETED)
    with org_context(books["org"]):
        assert reverse(entry).number


def test_assert_accepts_cost_for_time_entries(books: dict[str, Any]) -> None:
    assert_accepts_cost(books["fit"])  # active: fine
    set_status(books["fit"], ProjectStatus.COMPLETED)
    with pytest.raises(ProjectClosed) as refused:
        assert_accepts_cost(books["fit"])
    assert refused.value.code == "projects.project.completed"


def test_a_bill_line_on_a_completed_project_is_refused() -> None:
    from numo9.purchases.bill_posting import approve
    from numo9.purchases.models import BillLine
    from tests.bill_helpers import bill, bill_books

    books = bill_books()
    org = books["org"]
    done = project(org, "DONE-1", "Finished job", status=ProjectStatus.COMPLETED)
    made = bill(books, [("1", "100")], supplier_invoice_no="NT-9")
    with org_context(org):
        BillLine.objects.filter(document=made).update(project=done)
    with pytest.raises(LedgerError) as refused:
        approve(made, books["owner"])
    assert "DONE-1 is completed" in str(refused.value)
