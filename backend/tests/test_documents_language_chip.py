"""X-02-T25 — the LanguageChip's API: a document's language and "Change for this document".

Acceptance (backend part): the chip reads the language a document prints in; on a draft the
language can be changed for that document only and is kept when it is issued; once issued it
can't change (409) — only regenerated.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.documents import issued
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    data = sales_books()
    data["people"] = people(data["org"])
    browser = Client()
    browser.force_login(data["people"]["owner"])
    data["client"] = browser
    return data


def _url(books: dict[str, Any], invoice: Any, suffix: str = "language") -> str:
    org = books["org"].public_id
    return f"/api/v1/o/{org}/documents/sales/invoice/{invoice.public_id}/{suffix}"


def test_draft_language_can_change_for_this_document_and_is_kept_at_issue(
    books: dict[str, Any],
) -> None:
    browser = books["client"]
    invoice = draft(books, [("1", "100.00", "sales.ON.standard")])
    state = browser.get(_url(books, invoice)).json()
    assert state == {
        "effective": {"primary": "en-ca", "secondary": "", "source": "organisation"},
        "issued": False,
        "chosen": "",
    }
    changed = browser.post(_url(books, invoice), {"language": "fr-ca"}, "application/json")
    assert changed.status_code == 200, changed.json()
    assert changed.json()["chosen"] == "fr-ca"
    assert changed.json()["effective"]["primary"] == "fr-ca"
    # A draft can't be regenerated, even with a chosen language.
    refused = browser.post(
        _url(books, invoice, "regenerate"), {"language": "en-ca"}, "application/json"
    )
    assert refused.status_code == 400
    approved = approve(invoice, books["people"]["owner"])
    with org_context(books["org"]):
        row = issued.rendition("invoice", approved.public_id)
    assert row is not None and (row.language, row.source) == ("fr-ca", "document")
    after = browser.get(_url(books, approved)).json()
    assert after["issued"] is True and after["effective"]["primary"] == "fr-ca"
    locked = browser.post(_url(books, approved), {"language": "en-ca"}, "application/json")
    assert locked.status_code == 409
    assert locked.json()["code"] == "documents.language.issued"


def test_bilingual_and_back_to_the_contact(books: dict[str, Any]) -> None:
    browser = books["client"]
    invoice = draft(books, [("1", "100.00", "sales.ON.standard")])
    both = browser.post(_url(books, invoice), {"language": "bilingual"}, "application/json").json()
    assert both["chosen"] == "bilingual"
    assert both["effective"] == {"primary": "en-ca", "secondary": "fr-ca", "source": "document"}
    back = browser.post(_url(books, invoice), {"language": ""}, "application/json").json()
    assert back["chosen"] == "" and back["effective"]["primary"] == "en-ca"
    assert (
        browser.post(_url(books, invoice), {"language": "de"}, "application/json").status_code
        == 400
    )


def test_quebec_draft_shows_french(books: dict[str, Any]) -> None:
    invoice = draft(books, [("1", "100.00", "sales.ON.standard")], province="QC")
    state = books["client"].get(_url(books, invoice)).json()
    assert state["effective"] == {"primary": "fr-ca", "secondary": "", "source": "quebec"}
