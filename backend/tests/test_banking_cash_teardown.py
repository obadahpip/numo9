"""F-07-T11 — the teardown fixture, end to end through the journals API the screens use: REFINED's
two manual journals crediting Petty Cash (docs/xero_teardown.md §5.8–5.9, §10.A) — journal 1
dated 3 Jun 2026 (Dr 5590 300.00, Dr 5515 26.99 + 89.10 + 1.13 / Cr Petty Cash 417.22) and
journal 2 dated 15 Jun 2026 (Dr 5920 576.95 / Cr Petty Cash 576.95), both entered on 15 Jun with
no money ever put into the float. Xero posted both and left Petty Cash at −994.17 with no warning.

- ``gap-27`` (the organisation ran with no real bank: a cash account went negative silently): the
  Petty Cash account is a bank account of type Cash with the default policy, and its balance
  never goes below zero without someone saying why;
- ``gap-33`` (journals bypass every control, no negative-cash warning): the same journals are
  checked before saving (``POST journals/check`` names "Petty Cash would be −417.22 on 3 Jun
  2026") and when posted — **blocked** (409 ``ledger.journal.negative_cash``) for the owner, who
  isn't an adviser, and nothing is written; **warned** (422
  ``ledger.journal.override_reason_required``) for the adviser, who posts each one only with a
  reason, kept on the journal and audited. The second journal names the running total, "Petty
  Cash would be −994.17 on 15 Jun 2026"; entered in the other order (journal 2 first, then the
  back-dated journal 1), the later trough is still found.

The browser half (the journal editor's inline panel on the same journals) is
frontend/e2e/gap-27-33.spec.ts.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.banking.services import create_bank_account
from numo9.ledger.models import JournalEntry, JournalOverride
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.assurance_helpers import POSTED_AT, at
from tests.journal_helpers import people
from tests.ledger_helpers import account

pytestmark = [pytest.mark.django_db, pytest.mark.gap("gap-27", "gap-33")]

FIRST = "Petty Cash would be −417.22 on 3 Jun 2026"
BOTH = "Petty Cash would be −994.17 on 15 Jun 2026"
REASONS = (
    "Owner paid the Ontario filing from personal funds; float topped up Monday.",
    "Owner paid the trade show travel personally; shareholder loan to follow.",
)


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="REFINED Interiors Inc.", time_zone="America/Toronto")
    found: dict[str, Any] = {"org": org, **people(org)}
    found["petty"] = create_bank_account(org, type="cash", display_name="Petty Cash")
    with org_context(org):
        for code, name in (
            ("5515", "Advertising & Promotions"),
            ("5590", "Business Fees & Licenses"),
            ("5920", "Travel"),
        ):
            found[code] = account(org, code, name)
    return found


def _browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _journal(books: dict[str, Any], number: int, **extra: Any) -> dict[str, Any]:
    petty = str(books["petty"].gl_account.public_id)
    if number == 1:
        date, narration = "2026-06-03", "Ontario Corporation"
        debits: tuple[tuple[str, str], ...] = (
            ("5590", "300.00"),
            ("5515", "26.99"),
            ("5515", "89.10"),
            ("5515", "1.13"),
        )
        total = "417.22"
    else:
        date, narration, debits, total = (
            "2026-06-15",
            "Las Vegas Trade Show",
            (("5920", "576.95"),),
            "576.95",
        )
    lines: list[dict[str, Any]] = [
        {"account": str(books[code].public_id), "debit": amount} for code, amount in debits
    ]
    lines.append({"account": petty, "credit": total})
    return {"date": date, "narration": narration, "lines": lines, **extra}


def _send(client: Client, org: Organisation, payload: dict[str, Any], suffix: str = "") -> Any:
    with at(POSTED_AT):  # both journals were entered on 15 Jun 2026
        return client.post(
            f"/api/v1/o/{org.public_id}/journals{suffix}", payload, content_type="application/json"
        )


def _messages(response: Any) -> list[str]:
    return [s["message"] for s in response.json()["shortfalls"]]


def _petty_balance(books: dict[str, Any]) -> Decimal:
    from numo9.ledger.cash_guard import balance

    with org_context(books["org"]):
        return balance(books["petty"].gl_account, dt.date(2026, 12, 31))


def test_blocked_for_the_owner_and_nothing_is_posted(books: dict[str, Any]) -> None:
    org, owner = books["org"], _browser(books["owner"])
    checked = _send(owner, org, _journal(books, 1), "/check")
    assert checked.status_code == 200
    assert (checked.json()["ok"], checked.json()["adviser"]) == (False, False)
    assert _messages(checked) == [FIRST]  # shown before saving

    for number, message in ((1, FIRST), (2, "Petty Cash would be −576.95 on 15 Jun 2026")):
        refused = _send(owner, org, _journal(books, number))
        assert refused.status_code == 409, refused.content
        answer = refused.json()
        assert (answer["code"], answer["adviser"]) == ("ledger.journal.negative_cash", False)
        assert answer["detail"].startswith(message)
        (shortfall,) = answer["shortfalls"]
        assert (shortfall["action"], shortfall["account_type"]) == ("block", "cash")
        assert shortfall["message"] == message

    # a reason doesn't help someone the policy blocks
    again = _send(owner, org, _journal(books, 1, override_reason=REASONS[0]))
    assert again.status_code == 409
    with org_context(org):
        assert not JournalEntry.objects.exists()
    assert _petty_balance(books) == Decimal("0.00")


def test_warned_for_the_adviser_who_posts_each_with_a_reason(books: dict[str, Any]) -> None:
    org, adviser, owner = books["org"], _browser(books["adviser"]), _browser(books["owner"])
    checked = _send(adviser, org, _journal(books, 1), "/check")
    assert (checked.json()["adviser"], _messages(checked)) == (True, [FIRST])

    asked = _send(adviser, org, _journal(books, 1))
    assert asked.status_code == 422, asked.content
    assert asked.json()["code"] == "ledger.journal.override_reason_required"
    assert asked.json()["shortfalls"][0]["action"] == "warn"
    assert _messages(asked) == [FIRST]
    first = _send(adviser, org, _journal(books, 1, override_reason=REASONS[0]))
    assert first.status_code == 201, first.content

    # journal 2 now names the running total — for the owner (blocked) and the adviser (warned)
    blocked = _send(owner, org, _journal(books, 2))
    assert (blocked.status_code, _messages(blocked)) == (409, [BOTH])
    warned = _send(adviser, org, _journal(books, 2))
    assert (warned.status_code, _messages(warned)) == (422, [BOTH])
    second = _send(adviser, org, _journal(books, 2, override_reason=REASONS[1]))
    assert second.status_code == 201, second.content

    assert _petty_balance(books) == Decimal("-994.17")
    with org_context(org):
        overrides = list(JournalOverride.objects.order_by("pk"))
        assert [(o.user, o.reason) for o in overrides] == [
            (books["adviser"], REASONS[0]),
            (books["adviser"], REASONS[1]),
        ]
        assert [o.shortfalls[0]["message"] for o in overrides] == [FIRST, BOTH]
        events = AuditEvent.objects.filter(action="ledger.journalentry.override").order_by("pk")
        assert [e.meta["shortfalls"] for e in events] == [[FIRST], [BOTH]]


def test_back_dated_journal_finds_the_later_trough(books: dict[str, Any]) -> None:
    org, adviser, owner = books["org"], _browser(books["adviser"]), _browser(books["owner"])
    assert _send(adviser, org, _journal(books, 2, override_reason=REASONS[1])).status_code == 201
    # journal 1, dated 3 Jun and entered on 15 Jun: 3 Jun alone is −417.22, but 15 Jun is worse
    blocked = _send(owner, org, _journal(books, 1))
    assert (blocked.status_code, _messages(blocked)) == (409, [BOTH])
    shortfall = blocked.json()["shortfalls"][0]
    assert (shortfall["at_date"], shortfall["date"]) == ("-417.22", "2026-06-03")
    assert (shortfall["lowest"], shortfall["lowest_on"]) == ("-994.17", "2026-06-15")
    warned = _send(adviser, org, _journal(books, 1))
    assert (warned.status_code, _messages(warned)) == (422, [BOTH])
    assert _send(adviser, org, _journal(books, 1, override_reason=REASONS[0])).status_code == 201
    assert _petty_balance(books) == Decimal("-994.17")
    with org_context(org):
        assert JournalEntry.objects.filter(date=dt.date(2026, 6, 3)).count() == 1
