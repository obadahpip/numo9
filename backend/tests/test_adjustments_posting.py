"""K-10-T05 — Post selected adjustments → manual journals through the C-04 approval workflow.

Acceptance: a posted adjustment appears in the trial balance's movement and leaves the draft
(adjustment) columns. Also: below the approval threshold it posts at once (manual journal of its
type, its book, narration, source); at or above it the journal is submitted for approval and the
adjustment stays a draft — still in the adjustment columns, not in the ledger — until an approver
approves (then Posted); a journal sent back is re-used on the next attempt; one refusal (unbalanced,
lock date) never stops the others and leaves nothing behind; posted, discarded and awaiting
adjustments are refused; a reversal of the journal doesn't touch the adjustment; a tax
adjustment posts to the tax book only.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.adjustments.adjusted_tb import adjusted_trial_balance
from numo9.adjustments.models import AdjustmentStatus
from numo9.adjustments.posting import POSTED, REFUSED, SUBMITTED, post_selected
from numo9.adjustments.validation import SOURCE_TYPE
from numo9.ledger.approvals import approve, reject
from numo9.ledger.models import JournalEntry, TaxAdjustmentCategory
from numo9.ledger.services import reverse
from numo9.ledger.trial_balance import trial_balance
from numo9.orgsettings.models import LockDate
from numo9.orgsettings.service import get_settings
from numo9.rbac.models import ApprovalLimit
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.adjustment_helpers import YEAR_END, chart, make_adjustment, teardown_postings

pytestmark = pytest.mark.django_db
D = Decimal
START = dt.date(2026, 1, 1)


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    author = User.objects.create_user("author@refined.ca", name="Ava Author")
    approver = User.objects.create_user("boss@refined.ca", name="Bo Boss")
    for user, role in ((author, "admin"), (approver, "owner")):
        OrganisationMember.objects.create(organisation=org, user=user, role=role)
    with org_context(org):
        acc = chart(org)
        teardown_postings(acc)
        ApprovalLimit.objects.create(user=approver, doc_type="journal", max_amount=D("99999"))
    return {"org": org, "author": author, "approver": approver, **acc}


@pytest.fixture(autouse=True)
def _active(books: dict[str, Any]) -> Iterator[None]:
    with org_context(books["org"]):
        yield


def threshold(org: Organisation, amount: str) -> None:
    settings = get_settings(org)
    settings.journal_approval_threshold = D(amount)
    settings.save()


def reclass(b: dict[str, Any], **fields: Any) -> Any:
    return make_adjustment(
        b["org"],
        [(b["petty"], "994.17", ""), (b["shareholder"], "", "994.17")],
        description="Reclass petty cash overdraft",
        journal_type="reclass",
        user=b["author"],
        **fields,
    )


def prepaid(b: dict[str, Any], amount: str = "120.00", **fields: Any) -> Any:
    return make_adjustment(
        b["org"],
        [(b["prepaid"], amount, ""), (b["fees"], "", amount)],
        description="Prepaid licence",
        user=b["author"],
        **fields,
    )


def row(code: str, book: str = "accounting") -> Any:
    return {r.code: r for r in adjusted_trial_balance(book, START, YEAR_END).rows}.get(code)


def test_posted_appears_in_tb_movement_and_leaves_the_draft_columns(books: dict[str, Any]) -> None:
    item = prepaid(books)
    assert row("1400").adjustment_debit == D("120.00") and row("1400").debit == D("0")
    [outcome] = post_selected([item], user=books["author"])
    assert outcome.outcome == POSTED and outcome.problems == []
    item.refresh_from_db()
    assert item.status == AdjustmentStatus.POSTED and item.posted_at is not None
    entry = item.journal
    assert entry is not None and entry.status == "posted" and entry.number is not None
    assert (entry.type, entry.journal_type, entry.date) == ("manual", "adjusting", YEAR_END)
    assert (entry.source_type, entry.source_id) == (SOURCE_TYPE, str(item.public_id))
    assert entry.narration == "AJE-1 · Prepaid licence"
    assert entry.posted_by_id == books["author"].pk
    after = row("1400")
    assert (after.debit, after.adjustment_debit, after.adjusted) == (
        D("120.00"),
        D("0"),
        D("120.00"),
    )
    assert after.adjustments == ()
    tb = {r.code: r.balance for r in trial_balance("accounting", as_of=YEAR_END).rows}
    assert tb["1400"] == D("120.00") and tb["5590"] == D("180.00")


def test_over_threshold_submitted_then_posted_on_approval(books: dict[str, Any]) -> None:
    threshold(books["org"], "500.00")
    big, small = reclass(books), prepaid(books)
    outcomes = post_selected([small, big], user=books["author"])
    assert [(o.adjustment.label, o.outcome) for o in outcomes] == [
        ("AJE-1", SUBMITTED),
        ("AJE-2", POSTED),
    ]
    big.refresh_from_db()
    assert big.status == AdjustmentStatus.DRAFT
    assert big.journal is not None and big.journal.status == "awaiting_approval"
    # still a proposal: in the adjustment columns, not in the ledger
    petty = row("1000")
    assert (petty.closing, petty.adjustment_debit) == (D("-994.17"), D("994.17"))
    assert [r.label for r in petty.adjustments] == ["AJE-1"]
    posted = approve(big.journal, books["approver"])
    big.refresh_from_db()
    assert big.status == AdjustmentStatus.POSTED and big.journal_id == posted.pk
    petty = row("1000")
    assert (petty.debit, petty.closing, petty.adjustment_debit) == (D("994.17"), D("0"), D("0"))


def test_sent_back_journal_is_reused(books: dict[str, Any]) -> None:
    threshold(books["org"], "100.00")
    item = prepaid(books)
    [first] = post_selected([item], user=books["author"])
    assert first.outcome == SUBMITTED and first.journal is not None
    reject(first.journal, books["approver"], "Wrong account")
    [second] = post_selected([item], user=books["author"])
    assert second.outcome == SUBMITTED and second.journal is not None
    assert second.journal.pk == first.journal.pk
    assert JournalEntry.objects.filter(source_type=SOURCE_TYPE).count() == 1


def test_one_refusal_never_stops_the_others(books: dict[str, Any]) -> None:
    bad = make_adjustment(books["org"], [(books["prepaid"], "5.00", ""), (books["fees"], "", "4")])
    good = prepaid(books)
    outcomes = post_selected([bad, good], user=books["author"])
    assert [o.outcome for o in outcomes] == [REFUSED, POSTED]
    assert {p["code"] for p in outcomes[0].problems} == {"ledger.journal.unbalanced"}
    bad.refresh_from_db()
    assert bad.status == AdjustmentStatus.DRAFT and bad.journal is None


def test_lock_date_refused_and_nothing_written(books: dict[str, Any]) -> None:
    LockDate(organisation=books["org"], module="gl", level="everyone", date=YEAR_END).save()
    item = prepaid(books)
    before = JournalEntry.objects.count()
    [outcome] = post_selected([item], user=books["author"])
    assert outcome.outcome == REFUSED
    assert outcome.problems[0]["code"] == "lock.violation"
    assert "lock date" in outcome.problems[0]["message"]
    item.refresh_from_db()
    assert item.status == AdjustmentStatus.DRAFT and item.journal is None
    assert JournalEntry.objects.count() == before


def test_only_drafts_not_awaiting(books: dict[str, Any]) -> None:
    item = prepaid(books)
    post_selected([item], user=books["author"])
    [again] = post_selected([item], user=books["author"])
    assert (again.outcome, again.problems[0]["code"]) == (REFUSED, "adjustments.not_draft")
    discarded = prepaid(books)
    discarded.status = AdjustmentStatus.DISCARDED
    discarded.save()
    [outcome] = post_selected([discarded], user=books["author"])
    assert outcome.problems[0]["code"] == "adjustments.not_draft"
    threshold(books["org"], "1.00")
    waiting = prepaid(books)
    post_selected([waiting], user=books["author"])
    [outcome] = post_selected([waiting], user=books["author"])
    assert outcome.problems[0]["code"] == "adjustments.awaiting_approval"


def test_reversal_leaves_the_adjustment_posted(books: dict[str, Any]) -> None:
    item = prepaid(books)
    [outcome] = post_selected([item], user=books["author"])
    assert outcome.journal is not None
    reverse(outcome.journal, user=books["author"])
    item.refresh_from_db()
    assert item.status == AdjustmentStatus.POSTED and item.journal_id == outcome.journal.pk


def test_tax_adjustment_posts_to_the_tax_book_only(books: dict[str, Any]) -> None:
    meals = TaxAdjustmentCategory.objects.get(key="meals_entertainment")
    item = make_adjustment(
        books["org"],
        [(books["travel"], "", "58.00"), (books["shareholder"], "58.00", "")],
        book="tax",
        journal_type="tax_adjustment",
        tax_categories={1: meals},
    )
    assert row("5920", "accounting").adjustment_credit == D("0")
    assert row("5920", "tax").adjustment_credit == D("58.00")
    [outcome] = post_selected([item], user=books["author"])
    assert outcome.outcome == POSTED, outcome.problems
    assert row("5920", "accounting").closing == D("576.95")
    assert row("5920", "tax").closing == D("518.95")
    assert {line.book for line in outcome.journal.lines.all()} == {"tax"}  # type: ignore[union-attr]
