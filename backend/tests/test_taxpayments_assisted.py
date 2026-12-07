"""G-09-T19 — assisted route: deep link + copy payload, record payment (date, confirmation,
source account) → confirmed + the same posting; duplicate-record detection (same obligation /
amount within 7 days). Acceptance: the assisted posting is identical to the provider posting."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.accounts.models import User
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments.assisted import assisted_payload, record_payment
from numo9.taxpayments.models import TaxPaymentError
from numo9.taxpayments.obligations import refresh
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.status_updates import confirm
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import chart_org
from tests.taxpayment_helpers import D, period, registration, tax_return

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
    with freeze_time("2026-10-25 15:00:00", tick=True):
        yield


def gst_org(name: str) -> dict[str, Any]:
    org = chart_org(name)
    owner = User.objects.create_user(f"owner@{name.split()[0].lower()}.ca", name="Owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    with org_context(org):
        ApprovalLimit.objects.create(
            organisation=org, user=owner, doc_type="tax_payment", max_amount=Decimal("50000")
        )
    rt = registration(org)
    tax_return(period(rt, D(2026, 8, 15)), {"113C": "1234.56"}, "filed")
    [obl] = refresh(org, ["sales_tax"])
    return {"org": org, "owner": owner, "obl": obl, "bank": chequing(org)}


def test_payload_with_deep_link_and_copy_values() -> None:
    ctx = gst_org("Payload Co.")
    payload = assisted_payload(ctx["obl"])
    assert payload == {
        "agency": "cra",
        "agency_label": "Canada Revenue Agency",
        "link": "https://www.canada.ca/en/revenue-agency/services/payments-cra.html",
        "business_number": "123456782",
        "program_account": "123456782RT0001",
        "period_end": "2026-09-30",
        "amount": "1234.56",
        "reference": "123456782RT0001 20260930",
    }
    assert assisted_payload(ctx["obl"], "fr-ca")["link"].startswith("https://www.canada.ca/fr/")


def test_assisted_posting_is_identical_to_the_provider_posting() -> None:
    provider = gst_org("Provider Co.")
    pay = start_payment(provider["obl"], source_account=provider["bank"]).payment
    by_provider = confirm(pay, "4418015300", payment_date=D(2026, 10, 20))
    assisted = gst_org("Assisted Co.")
    recorded = record_payment(
        assisted["obl"],
        assisted["owner"],
        paid_on=D(2026, 10, 20),
        confirmation_no="CRA-7781",
        source_account=assisted["bank"],
    )
    assert (recorded.route, recorded.status, recorded.confirmation_no) == (
        "assisted",
        "confirmed",
        "CRA-7781",
    )
    with org_context(provider["org"]):
        by_provider.refresh_from_db()
    with org_context(assisted["org"]):
        recorded.refresh_from_db()
        assisted["obl"].refresh_from_db()
    assert (
        journal_lines(recorded.journal)
        == journal_lines(by_provider.journal)
        == [
            ("gst_hst_payable", "1234.56", "0.00", "both"),
            ("1010", "0.00", "1234.56", "both"),
        ]
    )
    assert recorded.journal.date == by_provider.journal.date == D(2026, 10, 20)  # type: ignore[union-attr]
    assert assisted["obl"].status == "paid"


def test_duplicate_detection_within_7_days() -> None:
    ctx = gst_org("Twice Co.")
    first = record_payment(
        ctx["obl"],
        ctx["owner"],
        paid_on=D(2026, 10, 20),
        confirmation_no="CRA-1",
        source_account=ctx["bank"],
        amount=Decimal("600.00"),
    )
    assert first.status == "confirmed"
    with pytest.raises(TaxPaymentError) as error:
        record_payment(
            ctx["obl"],
            ctx["owner"],
            paid_on=D(2026, 10, 24),
            confirmation_no="CRA-2",
            source_account=ctx["bank"],
            amount=Decimal("600.00"),
        )
    item = error.value.error_dict["obligation"][0]
    assert item.code == "taxpayments.record.duplicate"
    assert "Did you already record this payment?" in item.messages[0]
    second = record_payment(
        ctx["obl"],
        ctx["owner"],
        paid_on=D(2026, 10, 24),
        confirmation_no="CRA-2",
        source_account=ctx["bank"],
        amount=Decimal("600.00"),
        confirm_duplicate=True,
    )
    assert second.status == "confirmed"


def test_refusals() -> None:
    ctx = gst_org("Refuse Co.")
    base = {"source_account": ctx["bank"], "confirmation_no": "X"}
    with pytest.raises(TaxPaymentError) as future:
        record_payment(ctx["obl"], ctx["owner"], paid_on=D(2026, 11, 1), **base)
    assert future.value.error_dict["paid_on"][0].code == "taxpayments.record.future"
    with pytest.raises(TaxPaymentError) as blank:
        record_payment(
            ctx["obl"],
            ctx["owner"],
            paid_on=D(2026, 10, 20),
            source_account=ctx["bank"],
            confirmation_no=" ",
        )
    assert blank.value.error_dict["confirmation_no"][0].code == "taxpayments.record.confirmation"
    start_payment(ctx["obl"])  # a provider payment in flight
    with pytest.raises(TaxPaymentError) as flight:
        record_payment(ctx["obl"], ctx["owner"], paid_on=D(2026, 10, 20), **base)
    assert flight.value.error_dict["obligation"][0].code == "taxpayments.record.in_flight"
