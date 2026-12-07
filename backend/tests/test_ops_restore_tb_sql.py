"""S-05-T07 — the restore drill's trial balance (infra/backup/restore/tb.sql) on the real schema:
one line per organisation, book and account; each book of each organisation sums to 0.00; the
accounting book equals the ledger's own figures. (Restoring a real backup needs the repository.)"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import pytest
from django.db import connection
from django.db.models import F, Q, Sum

from numo9.ledger import year_end_fixture
from numo9.ledger.models import JournalLine

pytestmark = pytest.mark.django_db
SQL = Path(__file__).resolve().parents[2] / "infra" / "backup" / "restore" / "tb.sql"


def trial_balance(as_of: str) -> list[tuple[str, str, str, Decimal]]:
    text = SQL.read_text(encoding="utf-8")
    statement = "\n".join(
        line for line in text.splitlines() if not line.startswith(("--", "\\"))
    ).replace(":as_of", "%s")
    with connection.cursor() as cursor:
        cursor.execute(statement.rstrip().rstrip(";"), [as_of])
        return [(str(o), b, c, Decimal(v)) for o, b, c, v in cursor.fetchall()]


def test_trial_balance_ties_and_matches_the_ledger() -> None:
    org = year_end_fixture.load()

    rows = trial_balance("2099-12-31")

    assert rows, "the fixture has posted lines"
    totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for public_id, book, _code, balance in rows:
        totals[(public_id, book)] += balance
    assert set(totals.values()) == {Decimal("0.00")}  # every book of every org balances
    assert {book for _, book in totals} == {"accounting", "tax"}
    expected = {
        row["account__code"]: row["balance"]
        for row in JournalLine._base_manager.filter(
            organisation=org,
            entry__status__in=["posted", "reversed"],
            book__in=["both", "accounting"],
        )
        .values("account__code")
        .annotate(balance=Sum(F("debit") - F("credit")))
        .exclude(Q(balance=0))
    }
    got = {code: balance for pid, book, code, balance in rows if book == "accounting"}
    assert got == expected


def test_as_of_cuts_off_later_entries() -> None:
    year_end_fixture.load()
    assert trial_balance("1990-01-01") == []
