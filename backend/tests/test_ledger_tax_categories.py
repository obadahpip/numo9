"""K-07-T04 — tax adjustment categories: the Schedule 1 lines book-tax differences fall under.

Acceptance: the seed is loaded (amortization add-back, CCA, 50 % meals, fines, reserves…, each
with its Schedule 1 line); a category is **required** on every tax-adjustment line on a revenue
or expense account (``ledger.journal.tax_category_required``) and not on balance-sheet lines; a
category goes on one-book lines only (``ledger.journal.tax_category_both``); an unknown key is
refused; the category is stored on the line, carried by a reversal and returned by the journals
API, which accepts it by key.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Account, JournalCategory, TaxAdjustmentCategory
from numo9.ledger.policy import JournalRuleError
from numo9.ledger.services import post_journal, reverse
from numo9.ledger.tax_categories import SEED, resolve
from numo9.ledger.validation import JournalInvalid, JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import chart, people
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Refined Interiors Inc.")


@pytest.fixture
def books(org: Organisation) -> dict[str, Any]:
    with org_context(org):
        found: dict[str, Any] = dict(chart(org))
        found["cca"] = account(org, "5410", "Capital cost allowance", subtype="amortisation")
        found["ucc"] = account(org, "1710", "Accumulated CCA", subtype="accumulated_amortisation")
    found.update(people(org))
    return found


def cca_spec(books: dict[str, Any], category: Any = "cca") -> JournalSpec:
    return JournalSpec(
        date=DAY,
        journal_type=JournalCategory.TAX_ADJUSTMENT,
        narration="CCA claim 2026",
        lines=(
            LineSpec(books["cca"], debit=Decimal("4500.00"), book="tax", tax_category=category),
            LineSpec(books["ucc"], credit=Decimal("4500.00"), book="tax"),
        ),
    )


def test_seed_loaded_with_schedule1_lines() -> None:
    rows = {c.key: c for c in TaxAdjustmentCategory.objects.all()}
    assert set(rows) == {key for key, *_rest in SEED}
    assert (rows["amortization"].schedule1_line, rows["amortization"].direction) == (
        "104",
        "addition",
    )
    assert (rows["cca"].schedule1_line, rows["cca"].direction) == ("403", "deduction")
    assert rows["meals_entertainment"].schedule1_line == "121"
    assert rows["fines_penalties"].schedule1_line == "128"
    assert str(rows["cca"]) == "Capital cost allowance"
    assert resolve("cca") == rows["cca"] and resolve(rows["cca"].pk) == rows["cca"]
    assert resolve("") is None


def test_required_on_tax_adjustment_pl_lines(org: Organisation, books: dict[str, Any]) -> None:
    with org_context(org), pytest.raises(JournalRuleError) as raised:
        post_journal(cca_spec(books, category=None), user=None)
    assert [e.code for e in raised.value.error_list] == ["ledger.journal.tax_category_required"]
    assert raised.value.messages[0].startswith("Line 1 (5410")


def test_stored_on_the_line_and_carried_by_the_reversal(
    org: Organisation, books: dict[str, Any]
) -> None:
    with org_context(org):
        entry = post_journal(cca_spec(books), user=None)
        lines = list(entry.lines.order_by("line_no"))
        assert [line.tax_category.key if line.tax_category else None for line in lines] == [
            "cca",
            None,  # the balance-sheet line needs no category
        ]
        mirror = reverse(entry, user=None)
        assert [line.tax_category_id for line in mirror.lines.order_by("line_no")] == [
            lines[0].tax_category_id,
            None,
        ]


def test_category_only_on_one_book_lines_and_must_exist(
    org: Organisation, books: dict[str, Any]
) -> None:
    with org_context(org):
        with pytest.raises(JournalInvalid) as both:
            post_journal(
                JournalSpec(
                    date=DAY,
                    lines=(
                        LineSpec(books["rent"], debit=Decimal("10.00"), tax_category="cca"),
                        LineSpec(books["chequing"], credit=Decimal("10.00")),
                    ),
                ),
                user=None,
            )
        assert [e.code for e in both.value.error_list] == ["ledger.journal.tax_category_both"]
        with pytest.raises(JournalInvalid) as unknown:
            post_journal(cca_spec(books, category="cca-typo"), user=None)
        assert "cca-typo" in unknown.value.messages[0]
        # An accounting-only line may say which add-back it is.
        entry = post_journal(
            JournalSpec(
                date=DAY,
                lines=(
                    LineSpec(
                        books["cca"],
                        debit=Decimal("3000.00"),
                        book="accounting",
                        tax_category="amortization",
                    ),
                    LineSpec(books["ucc"], credit=Decimal("3000.00"), book="accounting"),
                ),
            ),
            user=None,
        )
        assert entry.lines.get(line_no=1).tax_category.key == "amortization"  # type: ignore[union-attr]


def test_journals_api_takes_and_returns_the_category(
    org: Organisation, books: dict[str, Any]
) -> None:
    client = Client()
    client.force_login(books["adviser"])
    path = f"/api/v1/o/{org.public_id}/journals"
    payload = {
        "date": DAY.isoformat(),
        "journal_type": "tax_adjustment",
        "narration": "CCA claim 2026",
        "lines": [
            {"account": str(books["cca"].public_id), "debit": "4500.00", "book": "tax"},
            {"account": str(books["ucc"].public_id), "credit": "4500.00", "book": "tax"},
        ],
    }
    refused = client.post(path, payload, content_type="application/json")
    assert refused.status_code == 400, refused.content
    assert "ledger.journal.tax_category_required" in refused.content.decode()
    payload["lines"][0]["tax_category"] = "cca"  # type: ignore[index]
    created = client.post(path, payload, content_type="application/json")
    assert created.status_code == 201, created.content
    line = created.json()["lines"][0]
    assert line["tax_category"]["key"] == "cca"
    assert line["tax_category"]["schedule1_line"] == "403"
    assert created.json()["lines"][1]["tax_category"] is None


def test_account_needs_no_category_outside_tax_adjustments(
    org: Organisation, books: dict[str, Any]
) -> None:
    with org_context(org):
        entry = post_journal(
            JournalSpec(
                date=DAY,
                lines=(
                    LineSpec(books["rent"], debit=Decimal("10.00")),
                    LineSpec(books["chequing"], credit=Decimal("10.00")),
                ),
            ),
            user=None,
        )
        assert all(line.tax_category_id is None for line in entry.lines.all())
        assert Account.objects.filter(pk=books["rent"].pk).exists()


def test_categories_endpoint_lists_the_picker_options(
    org: Organisation, books: dict[str, Any]
) -> None:
    """K-07-T18 — GET tax-adjustment-categories: the active categories in the picker's order,
    with their translated name, description and Schedule 1 line."""
    client = Client()
    client.force_login(books["adviser"])
    sent = client.get(f"/api/v1/o/{org.public_id}/tax-adjustment-categories")
    assert sent.status_code == 200
    rows = sent.json()["results"]
    assert [row["key"] for row in rows] == [key for key, *_rest in SEED]
    cca = next(row for row in rows if row["key"] == "cca")
    assert cca == {
        "key": "cca",
        "name": "Capital cost allowance",
        "description": "Capital cost allowance claimed instead of book amortization.",
        "schedule1_line": "403",
        "direction": "deduction",
    }
    TaxAdjustmentCategory.objects.filter(key="reserves_start").update(is_active=False)
    keys = [
        row["key"]
        for row in client.get(f"/api/v1/o/{org.public_id}/tax-adjustment-categories").json()[
            "results"
        ]
    ]
    assert "reserves_start" not in keys
