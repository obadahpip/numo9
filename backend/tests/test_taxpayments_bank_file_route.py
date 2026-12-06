"""G-09-T18 — bank-file route: generate the file (P-06-T11), status submitted on download, the
"confirm when the bank processed it" action → confirmed + posting. Acceptance: the same posting
as the provider route."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import override_settings
from freezegun import freeze_time

from numo9.eft import service as eft
from numo9.taxpayments.bank_file_route import confirm_bank_processed, download
from numo9.taxpayments.history import timeline
from numo9.taxpayments.models import TaxPaymentError
from numo9.taxpayments.obligations import refresh
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.provider_route import send
from numo9.tenancy.context import org_context
from tests.eft_helpers import originator
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import chart_org
from tests.taxpayment_helpers import D, period, registration, tax_return
from tests.taxprovider_helpers import route

pytestmark = pytest.mark.django_db


def journal_lines(entry: Any) -> list[tuple[str, str, str, str]]:
    with org_context(entry.organisation):
        return [
            (
                line.account.system_role or line.account.code,
                f"{line.debit:.2f}",
                f"{line.credit:.2f}",
                line.book,
            )
            for line in entry.lines.select_related("account").order_by("line_no")
        ]


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with (
        freeze_time("2026-10-20 15:00:00", tick=True),
        override_settings(NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES=True),
    ):
        yield


def test_bank_file_route_posts_the_same_as_the_provider_route() -> None:
    org = chart_org()
    bank = chequing(org)
    route(
        org,
        "bank_file",
        bank_file_format="cpa005",
        bank_file_originator=originator(org),
        source_account=bank,
    )
    rt = registration(org)
    tax_return(period(rt, D(2026, 8, 15)), {"113C": "1234.56"}, "filed")
    [obl] = refresh(org, ["sales_tax"])
    pay = send(start_payment(obl, payment_date=D(2026, 10, 20)).payment)
    assert (pay.status, pay.route, pay.provider_key) == ("initiated", "bank_file", "bank_file")
    assert pay.provider_ref.startswith("BF-") and pay.details["artifact"]["format"] == "cpa005"
    name, content = download(pay)
    assert name.startswith("TAX-") and eft.validate(content) == []
    with org_context(org):
        pay.refresh_from_db()
    assert pay.status == "submitted"
    with pytest.raises(TaxPaymentError) as empty:
        confirm_bank_processed(pay, "  ")
    assert empty.value.error_dict["confirmation_no"][0].code == "taxpayments.bank_file.confirmation"
    done = confirm_bank_processed(pay, "RBC 7731-0042")
    assert (done.status, done.confirmation_no) == ("confirmed", "RBC 7731-0042")
    assert journal_lines(done.journal) == [  # identical to the provider route (G-09-T17)
        ("gst_hst_payable", "1234.56", "0.00", "both"),
        ("1010", "0.00", "1234.56", "both"),
    ]
    with org_context(org):
        obl.refresh_from_db()
    assert (obl.amount_paid, obl.status) == (pay.amount, "paid")
    assert [(e.from_status, e.to_status) for e in timeline(done)] == [
        ("", "initiated"),
        ("initiated", "submitted"),
        ("submitted", "confirmed"),
    ]


def test_not_on_the_bank_file_route() -> None:
    org = chart_org()
    rt = registration(org)
    tax_return(period(rt, D(2026, 8, 15)), {"113C": "100.00"}, "filed")
    [obl] = refresh(org, ["sales_tax"])
    pay = start_payment(obl).payment
    with pytest.raises(TaxPaymentError) as error:
        download(pay)
    assert error.value.error_dict["route"][0].code == "taxpayments.bank_file.route"
