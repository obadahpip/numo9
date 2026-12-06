"""N-07-T09 — the payment hook ``mark_paid(remittance, confirmation, bank_account)`` for G-09:
posts Dr liabilities / Cr bank, idempotent.

Acceptance: second call is a no-op (unit + idempotency: same confirmation or same key → the first
payment back, created False, one journal). Also: the journal's lines, type, category, date, source
and narration; the remittance paid with its status event; a part payment split pro rata and the
rest paying exactly what is left per liability; a run posted after payment paid for the balance;
refusals (no confirmation, another organisation's bank account, more than the balance, nothing
left, the Payroll lock date); audit.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.audit.models import AuditEvent
from numo9.ledger.models import JournalEntry
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.payroll.models import PayItemKind, PayRunLine
from numo9.payroll.posting import post
from numo9.remittances.aggregation import refresh
from numo9.remittances.models import Remittance, RemittanceError, RemittancePayment
from numo9.remittances.payments import allocate, mark_paid
from numo9.tenancy.context import org_context
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import posted_run, profile

pytestmark = pytest.mark.django_db

D = dt.date
PAID_ON = D(2027, 1, 12)


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2027-01-12 17:00:00", tick=True):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    profile(org, "regular")
    post(approved_run(org, team), team["dana"])
    remittance = refresh(org, PAY_DATE)
    assert remittance is not None and remittance.status == "due"
    return {"org": org, "team": team, "rem": remittance, "bank": chequing(org)}


def codes(error: RemittanceError) -> set[str]:
    return {e.code for errors in error.error_dict.values() for e in errors if e.code}


def lines(entry: JournalEntry) -> list[tuple[str, str, str]]:
    with org_context(entry.organisation):
        return [
            (line.account.code, f"{line.debit:.2f}", f"{line.credit:.2f}")
            for line in entry.lines.select_related("account").order_by("line_no")
        ]


def reload(rem: Remittance) -> Remittance:
    with org_context(rem.organisation):
        found: Remittance = Remittance.objects.get(pk=rem.pk)
        return found


def test_mark_paid_posts_dr_liabilities_cr_bank(ctx: dict[str, Any]) -> None:
    result = mark_paid(ctx["rem"], "4418-0153", ctx["bank"], paid_on=PAID_ON)
    assert result.created
    entry, payment = result.journal, result.payment
    assert lines(entry) == [
        ("2210", "573.08", "0.00"),
        ("2220", "204.62", "0.00"),
        ("2230", "764.20", "0.00"),
        ("1010", "0.00", "1541.90"),
    ]
    assert (entry.type, entry.journal_type, entry.date) == ("payment", "payroll", PAID_ON)
    assert (entry.source_type, entry.source_id) == ("remittances.payment", str(payment.public_id))
    assert entry.narration == (
        "Remittance 2026-12-01 – 2026-12-31 · RP 123456782 RP 0001 · confirmation 4418-0153"
    )
    assert (payment.method, payment.amount, payment.paid_on) == (
        "g09",
        Decimal("1541.90"),
        PAID_ON,
    )
    assert payment.allocation == {
        "cpp_payable": "573.08",
        "ei_payable": "204.62",
        "income_tax_payable": "764.20",
    }
    rem = reload(ctx["rem"])
    assert (rem.status, rem.paid_amount, rem.balance) == ("paid", Decimal("1541.90"), Decimal("0"))
    with org_context(ctx["org"]):
        actions = list(
            AuditEvent.objects.filter(object_id=str(rem.public_id))
            .order_by("id")
            .values_list("action", flat=True)
        )
        recorded = AuditEvent.objects.get(action="remittances.remittance.payment_recorded")
    assert actions[-2:] == [
        "remittances.remittance.payment_recorded",
        "remittances.remittance.paid",
    ]
    assert recorded.meta == {
        "method": "g09",
        "confirmation": "4418-0153",
        "amount": "1541.90",
        "paid_on": "2027-01-12",
        "bank_account": "RBC Chequing",
        "journal": entry.number,
    }
    assert recorded.actor_user is None  # the G-09 hook runs as the system


def test_second_call_is_a_no_op(ctx: dict[str, Any]) -> None:
    first = mark_paid(ctx["rem"], "4418-0153", ctx["bank"], idempotency_key="g09:pay-77")
    again = mark_paid(ctx["rem"], " 4418-0153 ", ctx["bank"], amount=Decimal("10.00"))
    by_key = mark_paid(ctx["rem"], "another", ctx["bank"], idempotency_key="g09:pay-77")
    assert first.created and not again.created and not by_key.created
    assert again.payment == by_key.payment == first.payment and again.journal == first.journal
    with org_context(ctx["org"]):
        assert RemittancePayment.objects.count() == 1
        assert JournalEntry.objects.filter(source_type="remittances.payment").count() == 1
    assert reload(ctx["rem"]).paid_amount == Decimal("1541.90")
    with pytest.raises(RemittanceError) as refused:
        mark_paid(ctx["rem"], "4418-0999", ctx["bank"])
    assert codes(refused.value) == {"remittances.payment.nothing_to_pay"}


def test_part_payment_then_the_rest(ctx: dict[str, Any]) -> None:
    part = mark_paid(ctx["rem"], "A-1", ctx["bank"], amount=Decimal("1000.00"))
    # Pro rata of 573.08 / 204.62 / 764.20 (1,541.90): 371.67 + 132.71 + 495.62 = 1,000.00.
    assert part.payment.allocation == {
        "cpp_payable": "371.67",
        "ei_payable": "132.71",
        "income_tax_payable": "495.62",
    }
    rem = reload(ctx["rem"])
    assert (rem.status, rem.balance) == ("due", Decimal("541.90"))
    rest = mark_paid(rem, "A-2", ctx["bank"])
    assert rest.payment.allocation == {
        "cpp_payable": "201.41",
        "ei_payable": "71.91",
        "income_tax_payable": "268.58",
    }
    assert reload(ctx["rem"]).status == "paid"


def test_a_run_after_payment_is_paid_for_the_balance(ctx: dict[str, Any]) -> None:
    org, team = ctx["org"], ctx["team"]
    mark_paid(ctx["rem"], "4418-0153", ctx["bank"])
    with org_context(org):
        worker = PayRunLine.objects.filter(run__run_type="regular").first().worker  # type: ignore[union-attr]
    posted_run(
        org,
        team,
        [
            (
                worker,
                [
                    (PayItemKind.EARNING, "bonus", "500.00"),
                    (PayItemKind.STATUTORY, "income_tax", "120.00"),
                ],
            )
        ],
        pay_date=D(2026, 12, 30),
    )
    rem = refresh(org, PAY_DATE)
    assert rem is not None and rem.recalculated_after_payment
    assert (rem.status, rem.balance) == ("due", Decimal("120.00"))  # due Jan 15, today Jan 12
    second = mark_paid(rem, "4418-0200", ctx["bank"])
    assert lines(second.journal) == [("2230", "120.00", "0.00"), ("1010", "0.00", "120.00")]
    assert reload(rem).status == "paid"


def test_refusals(ctx: dict[str, Any]) -> None:
    rem, bank = ctx["rem"], ctx["bank"]
    cases: list[tuple[tuple[Any, ...], dict[str, Any], str]] = [
        (("  ", bank), {}, "remittances.payment.confirmation"),
        (("X-1", None), {}, "remittances.payment.bank_account"),
        (
            ("X-1", chequing(chart_org("Other Co."))),
            {},
            "remittances.payment.bank_account",
        ),
        (("X-1", bank), {"amount": Decimal("1541.91")}, "remittances.payment.amount"),
        (("X-1", bank), {"amount": Decimal("0.00")}, "remittances.payment.amount"),
    ]
    for args, kwargs, code in cases:
        with pytest.raises(RemittanceError) as refused:
            mark_paid(rem, *args, **kwargs)
        assert codes(refused.value) == {code}
    with org_context(ctx["org"]):
        LockDate(organisation=ctx["org"], module="payroll", level="everyone", date=PAID_ON).save()
    with pytest.raises(LockedPeriod):
        mark_paid(rem, "X-1", bank, paid_on=PAID_ON)
    assert reload(rem).paid_amount == Decimal("0.00")


def test_allocate_rounding() -> None:
    owed = {"a": Decimal("0.01"), "b": Decimal("0.01"), "c": Decimal("0.01")}
    split = allocate(owed, Decimal("0.02"))
    assert sum(split.values()) == Decimal("0.02")
    assert allocate({"a": Decimal("5.00"), "b": Decimal("0.00")}, Decimal("5.00")) == {
        "a": Decimal("5.00")
    }
