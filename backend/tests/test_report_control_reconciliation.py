"""K-03-T05 — control vs sub-ledger reconciliation (integration, gap-54): on the historical
receivables and payables fixtures the AR / AP control account equals the open items at every
as-at date (difference 0.00); a journal injected onto the control account **without a contact**
makes the difference and is named (number, date, amount, journal link) with nothing left
unexplained, and only from its date; a journal **with** a contact counts in the sub-ledger
(C-03 contact-on-line) — it shows in the aging and leaves no difference. Through the run API the
red alert and the offending journal's row come back; the export answers."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Account, JournalEntry, SystemRole
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports.aging import age_side
from numo9.reports.control import reconcile_control
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from tests.ap_aging_helpers import historical_payables
from tests.ar_aging_helpers import AS_AT, historical_books

pytestmark = pytest.mark.django_db
D = Decimal
ZERO = D("0.00")
DATES = (dt.date(2026, 4, 30), AS_AT, dt.date(2026, 7, 31), dt.date(2026, 12, 31))


def journal(
    books: dict[str, Any], role: str, other: Any, amount: str, day: dt.date, **kw: Any
) -> JournalEntry:
    org = books["org"]
    with org_context(org):
        control = Account.objects.get(system_role=role)
        if kw.pop("loose", True):
            # A ledger migrated from elsewhere (or an account set up without the flag, C-03)
            # can carry control-account lines without a contact: what the check is for.
            Account.objects.filter(pk=control.pk).update(require_contact=False)
        debit_control = kw.pop("debit_control", True)
        contact = kw.pop("contact", None)
        lines = (
            LineSpec(control, debit=D(amount), contact=contact)
            if debit_control
            else LineSpec(control, credit=D(amount), contact=contact),
            LineSpec(other, credit=D(amount))
            if debit_control
            else LineSpec(other, debit=D(amount)),
        )
        return post_journal(
            JournalSpec(
                date=day, narration=kw.pop("narration", "Year-end adjustment"), lines=lines
            ),
            organisation=org,
            user=books["owner"],
        )


def test_receivables_fixture_reconciles_at_every_date() -> None:
    books = historical_books()
    with org_context(books["org"]):
        for day in DATES:
            found = reconcile_control(books["org"], "receivables", day)
            assert found.difference == ZERO and found.reconciled, day
            assert found.offending == []
        assert reconcile_control(books["org"], "receivables", AS_AT).control_balance == D("1207.50")


def test_payables_fixture_reconciles_at_every_date() -> None:
    books = historical_payables()
    with org_context(books["org"]):
        for day in DATES:
            found = reconcile_control(books["org"], "payables", day)
            assert found.difference == ZERO, (day, found)
        assert reconcile_control(books["org"], "payables", AS_AT).control_balance == D("1370.00")


def test_injected_journal_without_contact_is_named() -> None:
    books = historical_books()
    org = books["org"]
    entry = journal(books, SystemRole.AR, books["revenue"], "75.00", dt.date(2026, 6, 15))
    with org_context(org):
        before = reconcile_control(org, "receivables", dt.date(2026, 6, 14))
        found = reconcile_control(org, "receivables", AS_AT)
    assert before.difference == ZERO  # not yet posted on 14 June
    assert found.difference == D("75.00") and not found.reconciled
    [named] = found.offending
    assert named.public_id == str(entry.public_id)
    assert named.amount == D("75.00") and named.date == dt.date(2026, 6, 15)
    assert named.number and named.url == f"/o/{org.public_id}/accounting/journals/{entry.public_id}"
    assert found.unexplained == ZERO

    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{org.public_id}/reports/ar-control-reconciliation"
    answer = client.get(f"{base}/run", {"as_of": AS_AT.isoformat()})
    assert answer.status_code == 200, answer.content
    body = answer.json()
    rows = {r["key"]: r for r in body["rows"]}
    assert rows["control"]["values"] == ["1282.50"]
    assert rows["subledger"]["values"] == ["1207.50"]
    assert rows[f"journal:{entry.public_id}"]["values"] == ["75.00"]
    assert named.number in rows[f"journal:{entry.public_id}"]["label"]
    assert body["totals"][0]["values"] == ["75.00"]
    [alert] = body["alerts"]
    assert alert["code"] == "reports.control.difference" and alert["level"] == "error"
    exported = client.get(f"{base}/export", {"as_of": AS_AT.isoformat(), "file": "csv"})
    assert exported.status_code == 200
    clean = client.get(f"{base}/run", {"as_of": "2026-06-14"}).json()
    assert clean["totals"][0]["values"] == ["0.00"] and clean["alerts"] == []


def test_journal_with_contact_counts_in_the_sub_ledger() -> None:
    books = historical_books()
    org = books["org"]
    entry = journal(
        books, SystemRole.AR, books["revenue"], "40.00", dt.date(2026, 6, 10), contact=books["on"]
    )
    with org_context(org):
        found = reconcile_control(org, "receivables", AS_AT)
        aging = age_side(org, "receivables", AS_AT)
    assert found.difference == ZERO and found.control_balance == D("1247.50")
    items = [a.item for a in aging.rows[books["on"].pk].items if a.item.kind == "journal"]
    assert [(i.ref, i.outstanding) for i in items] == [(str(entry.public_id), D("40.00"))]


def test_payables_injected_journal_is_named() -> None:
    books = historical_payables()
    org = books["org"]
    entry = journal(
        books, SystemRole.AP, books["expense"], "60.00", dt.date(2026, 6, 5), debit_control=False
    )
    with org_context(org):
        found = reconcile_control(org, "payables", AS_AT)
    assert found.difference == D("60.00")
    assert [j.public_id for j in found.offending] == [str(entry.public_id)]
    result = registry.get("ap_control_reconciliation").run(org, {"as_of": AS_AT.isoformat()})
    assert result.totals[0].values == [D("60.00")]
    assert result.alerts and result.alerts[0]["code"] == "reports.control.difference"
