"""K-07-T08 — the book of a posted line is immutable (ADR-0008 §5): the Django guard and the
database trigger refuse changing it, and a recode refuses book changes with a message saying how
to correct it (reverse, or a tax adjustment journal); a recode's re-post keeps every line's book.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.utils import DatabaseError
from django.test import Client

from numo9.ledger.models import JournalLine, JournalLocked
from numo9.ledger.recode_preview import preview
from numo9.tenancy.context import org_context
from tests.recode_helpers import recode_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return recode_books()


def on_revenue(books: dict[str, Any]) -> dict[str, Any]:
    return {
        "conditions": [{"field": "account", "op": "is", "value": str(books["revenue"].public_id)}]
    }


def test_posted_line_book_change_refused_by_guard_and_database(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        line = JournalLine.objects.filter(entry=books["entries"][0]).first()
        assert line is not None and line.book == "both"
        line.book = "tax"
        with pytest.raises(JournalLocked):
            line.save()
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("UPDATE ledger_journalline SET book = 'tax' WHERE id = %s", [line.pk])
        line.refresh_from_db()
        assert line.book == "both"


def test_recode_refuses_a_book_change_with_a_message(books: dict[str, Any]) -> None:
    with org_context(books["org"]), pytest.raises(ValidationError) as caught:
        preview(books["org"], on_revenue(books), {"book": "tax"}, books["adviser"])
    (error,) = caught.value.error_dict["changes"]
    assert error.code == "ledger.recode.book_immutable"
    assert "Reverse the journal" in error.messages[0]


def test_recode_api_refuses_a_book_change(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/recode/"
    body = {"criteria": on_revenue(books), "changes": {"book": "accounting"}}
    for step in ("preview", "execute"):
        refused = client.post(f"{base}{step}", body, content_type="application/json")
        assert refused.status_code == 400
        assert refused.json()["code"] == "ledger.recode.book_immutable"
