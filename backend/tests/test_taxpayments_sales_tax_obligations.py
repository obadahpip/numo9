"""G-09-T04 — obligation builder: GST/HST from the G-03 returns (net tax, refund case), QST from
G-04. Acceptance: a fixture period with net tax 1,234.56 → an obligation of 1,234.56."""

from __future__ import annotations

from decimal import Decimal

import pytest

from numo9.taxpayments.models import TaxObligation
from numo9.taxpayments.obligations import refresh
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.taxpayment_helpers import D, period, registration, tax_return

pytestmark = pytest.mark.django_db


def obligations(org: Organisation) -> list[TaxObligation]:
    with org_context(org):
        return list(TaxObligation.objects.order_by("due_date", "kind"))


def test_gst_period_net_1234_56_gives_an_obligation_of_1234_56() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    rt = registration(org)
    q3 = period(rt, D(2026, 8, 15))
    filed = tax_return(q3, {"109": "1234.56", "113A": "1234.56", "113C": "1234.56"}, "filed")
    [row] = refresh(org)
    assert (row.kind, row.agency, row.amount_due, row.balance, row.status) == (
        "gst_hst",
        "cra",
        Decimal("1234.56"),
        Decimal("1234.56"),
        "owing",
    )
    assert (row.period_start, row.period_end, row.due_date) == (
        D(2026, 7, 1),
        D(2026, 9, 30),
        q3.payment_due_date,
    )
    assert (row.program_account, row.registration_id, row.return_filed) == (
        "123456782RT0001",
        rt.pk,
        True,
    )
    assert row.natural_key == f"gst_hst:{q3.public_id}"
    assert row.details["return"] == str(filed.public_id)
    assert refresh(org)[0].pk == row.pk and len(obligations(org)) == 1  # rebuilt in place


def test_draft_return_warns_not_filed_and_refund_is_never_payable() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    rt = registration(org)
    tax_return(period(rt, D(2026, 2, 1)), {"113C": "-412.10"}, "filed")
    tax_return(period(rt, D(2026, 5, 1)), {"113C": "980.00"})
    assert len(refresh(org)) == 2
    refund, draft = obligations(org)
    assert (refund.status, refund.balance) == ("refund_expected", Decimal("-412.10"))
    assert (draft.status, draft.return_filed) == ("owing", False)
    assert draft.details["return_status"] == "draft"


def test_qst_from_line_213_with_revenu_quebec() -> None:
    org = Organisation.objects.create(name="Boulangerie Laval Inc.")
    qst = registration(org, "qst", "monthly")
    june = period(qst, D(2026, 6, 10))
    tax_return(june, {"209": "650.00", "213": "650.00"}, "filed")
    [row] = refresh(org)
    assert (row.kind, row.agency, row.program_account, row.amount_due) == (
        "qst",
        "rq",
        "1234567890TQ0001",
        Decimal("650.00"),
    )
    assert (row.period_start, row.period_end) == (D(2026, 6, 1), D(2026, 6, 30))


def test_period_without_a_return_has_no_obligation_yet() -> None:
    org = Organisation.objects.create(name="Empty Co.")
    registration(org)
    assert refresh(org) == []
