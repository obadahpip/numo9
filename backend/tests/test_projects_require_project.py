"""J-01-T04 — the account flag "require a project" (the C-01 flag pattern) and its posting rule.

Acceptance: a line without a project on an account that requires one is refused when posted
(``ledger.journal.project_required``, naming the line and the account) — manual journals and
documents alike; with a project it posts; the flag is read and changed through the accounts API
and the manual journal API takes a project per line.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import JournalLine, LedgerError
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.ledger_helpers import account
from tests.project_helpers import project

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 11, 4)


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    with org_context(org):
        bank = account(org, "1000", "Chequing", subtype="bank")
        payable = account(org, "2100", "Accrued liabilities", subtype="current_liability")
        materials = account(org, "5100", "Job materials")
        materials.require_project = True
        materials.save()
    return {
        "org": org,
        "bank": bank,
        "payable": payable,
        "materials": materials,
        "reno": project(org),
    }


def spec(books: dict[str, Any], project: Any = None) -> JournalSpec:
    return JournalSpec(
        date=DAY,
        lines=(
            LineSpec(books["materials"], debit=D("250.00"), project=project),
            LineSpec(books["bank"], credit=D("250.00")),
        ),
    )


def test_a_line_without_project_on_a_flagged_account_is_refused(books: dict[str, Any]) -> None:
    with org_context(books["org"]), pytest.raises(LedgerError) as refused:
        post_journal(spec(books))
    assert [e.code for e in refused.value.error_list] == ["ledger.journal.project_required"]
    assert "Line 1: 5100 · Job materials requires a project" in str(refused.value)


def test_with_a_project_it_posts(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        entry = post_journal(spec(books, books["reno"]))
        assert JournalLine.objects.get(entry=entry, line_no=1).project_id == books["reno"].pk


def test_an_unflagged_account_needs_no_project(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        books["materials"].require_project = False
        books["materials"].save()
        assert post_journal(spec(books)).number


def test_documents_follow_the_flag_too() -> None:
    from numo9.purchases.bill_posting import BillRefused, approve
    from numo9.purchases.models import BillLine
    from tests.bill_helpers import bill, bill_books

    books = bill_books()
    org = books["org"]
    with org_context(org):
        books["expense"].require_project = True
        books["expense"].save()
    made = bill(books, [("1", "100")], supplier_invoice_no="NT-1")
    with pytest.raises((LedgerError, BillRefused)) as refused:
        approve(made, books["owner"])
    assert "requires a project" in str(refused.value)
    with org_context(org):
        BillLine.objects.filter(document=made).update(project=project(org))
    assert approve(made, books["owner"]).journal_entry_id


def test_the_flag_through_the_accounts_and_journals_api(books: dict[str, Any]) -> None:
    org = books["org"]
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}"
    url = f"{base}/accounts/{books['materials'].public_id}"
    assert client.get(url).json()["require_project"] is True
    changed = client.patch(url, {"require_project": False}, content_type="application/json")
    assert changed.status_code == 200 and changed.json()["require_project"] is False
    client.patch(url, {"require_project": True}, content_type="application/json")
    lines = [
        {"account": str(books["materials"].public_id), "debit": "80.00", "credit": "0"},
        {"account": str(books["payable"].public_id), "debit": "0", "credit": "80.00"},
    ]
    body = {"date": DAY.isoformat(), "narration": "Lumber", "lines": lines}
    refused = client.post(f"{base}/journals", body, content_type="application/json")
    assert refused.status_code in (400, 422), refused.content
    assert "ledger.journal.project_required" in refused.content.decode()
    lines[0]["project"] = str(books["reno"].public_id)
    posted = client.post(f"{base}/journals", body, content_type="application/json")
    assert posted.status_code == 201, posted.content
    assert posted.json()["lines"][0]["project"]["code"] == "RENO-24"
    lines[0]["project"] = "00000000-0000-0000-0000-000000000000"
    unknown = client.post(f"{base}/journals", body, content_type="application/json")
    assert unknown.status_code == 400 and "project" in unknown.json()["lines"]["0"]
