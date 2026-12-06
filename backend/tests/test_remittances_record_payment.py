"""N-07-T10 — manual record-payment flow (reference, date, bank account) until G-09.

Acceptance: status paid; JE posted (integration: Omar records the November-style payment made in
his bank; the payment journal Dr liabilities / Cr bank is posted on the payment date and the
remittance is paid). Also: recorded with the person (audit), recording the same reference twice
changes nothing, the date can't be in the future or before the period, a signed-in person is
required, the negative-cash policy asks for a reason when the bank goes below zero.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.audit.models import AuditEvent
from numo9.ledger.models import JournalEntry
from numo9.ledger.policy import NegativeBalanceWarning
from numo9.payroll.posting import post
from numo9.remittances.aggregation import refresh
from numo9.remittances.models import Remittance, RemittanceError
from numo9.remittances.payments import record_payment
from numo9.tenancy.context import org_context
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile

pytestmark = pytest.mark.django_db

D = dt.date
REASON = "Paid from the line of credit attached to chequing"


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2027-01-14 17:00:00", tick=True):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    profile(org, "regular")
    post(approved_run(org, team), team["dana"])
    remittance = refresh(org, PAY_DATE)
    assert remittance is not None
    return {"org": org, "rem": remittance, "bank": chequing(org), **team}


def codes(error: RemittanceError) -> set[str]:
    return {e.code for errors in error.error_dict.values() for e in errors if e.code}


def test_recorded_payment_posts_the_journal_and_pays(ctx: dict[str, Any]) -> None:
    with pytest.raises(NegativeBalanceWarning):  # the bank would go below zero: give a reason
        record_payment(
            ctx["rem"],
            reference="RBC-2027-0113",
            paid_on=D(2027, 1, 13),
            bank_account=ctx["bank"],
            user=ctx["omar"],
        )
    result = record_payment(
        ctx["rem"],
        reference="RBC-2027-0113",
        paid_on=D(2027, 1, 13),
        bank_account=ctx["bank"],
        user=ctx["omar"],
        override_reason=REASON,
    )
    assert result.created and result.payment.method == "manual"
    entry = result.journal
    with org_context(ctx["org"]):
        posted = [
            (line.account.code, f"{line.debit:.2f}", f"{line.credit:.2f}")
            for line in entry.lines.select_related("account").order_by("line_no")
        ]
    assert posted == [
        ("2210", "573.08", "0.00"),
        ("2220", "204.62", "0.00"),
        ("2230", "764.20", "0.00"),
        ("1010", "0.00", "1541.90"),
    ]
    assert entry.date == D(2027, 1, 13) and entry.status == "posted"
    with org_context(ctx["org"]):
        rem = Remittance.objects.get(pk=ctx["rem"].pk)
        recorded = AuditEvent.objects.get(action="remittances.remittance.payment_recorded")
        paid = AuditEvent.objects.get(action="remittances.remittance.paid")
    assert (rem.status, rem.paid_amount) == ("paid", Decimal("1541.90"))
    assert recorded.actor_user == ctx["omar"] == paid.actor_user
    assert recorded.meta["method"] == "manual" and recorded.meta["confirmation"] == "RBC-2027-0113"
    again = record_payment(
        rem,
        reference="RBC-2027-0113",
        paid_on=D(2027, 1, 13),
        bank_account=ctx["bank"],
        user=ctx["omar"],
    )
    assert not again.created and again.journal == entry
    with org_context(ctx["org"]):
        assert JournalEntry.objects.filter(source_type="remittances.payment").count() == 1


def test_refusals(ctx: dict[str, Any]) -> None:
    base: dict[str, Any] = {
        "reference": "RBC-1",
        "paid_on": D(2027, 1, 13),
        "bank_account": ctx["bank"],
        "user": ctx["omar"],
    }
    for change, code in (
        ({"user": None}, "remittances.payment.person"),
        ({"paid_on": None}, "remittances.payment.date"),
        ({"paid_on": D(2027, 1, 15)}, "remittances.payment.future"),
        ({"paid_on": D(2026, 11, 30)}, "remittances.payment.early"),
        ({"reference": ""}, "remittances.payment.confirmation"),
    ):
        with pytest.raises(RemittanceError) as refused:
            record_payment(ctx["rem"], **{**base, **change})
        assert codes(refused.value) == {code}
