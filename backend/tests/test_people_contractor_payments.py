"""N-11-T07 — contractor payments path: payments via bills / AP or a contractor run, without
deductions, mapped to T4A box 048.

Acceptance: the payment appears on the T4A worksheet (``numo9.yearend.t4a.collect``) of the
contractor, box 048. Also: the contractor run produces no pay-run line or statutory item (gross =
net, deductions 0.00), the worker gets a supplier contact with the T4A flag on first payment, an
employee (or a worker reclassified later, before the effective date) is refused, a pay run refuses
the contractor, a mapped expense account goes to its box, all or nothing, and the T4A slip built
by N-08 holds the payments.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.ledger.models import Account
from numo9.people import classification, lifecycle
from numo9.people.classification_engine import apply_suggestion
from numo9.people.contractor_payments import (
    ContractorItem,
    contractor_run,
    pay_contractor,
    supplier_contact,
    t4a_worksheet,
)
from numo9.purchases.models import Bill, BillPayment, BillPaymentStatus
from numo9.tenancy.context import org_context
from numo9.yearend.models import Slip, SlipType, T4ABoxMapping
from numo9.yearend.t4a import build_t4a_slips
from tests.ap_aging_helpers import fund
from tests.payment_helpers import payment_books
from tests.people_helpers import worker
from tests.test_people_classification_reclassification import SCENARIOS
from tests.yearend_helpers import slip_year

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    org = books["org"]
    fund(books, "50000.00", dt.date(2025, 1, 2))
    books["ravi"] = worker(
        org,
        legal_first_name="Ravi",
        legal_last_name="Singh",
        email="ravi@x.ca",
        type="contractor",
    )
    books["lina"] = worker(
        org, legal_first_name="Lina", legal_last_name="Haddad", email="lina@x.ca", type="contractor"
    )
    books["maya"] = worker(org)  # an employee
    return books


def test_contractor_run_pays_through_ap_without_deductions_and_lands_in_box_048(
    books: dict[str, Any],
) -> None:
    from numo9.payroll.run_models import PayRunItem, PayRunLine

    org, ravi, lina = books["org"], books["ravi"], books["lina"]
    assert ravi.contact_id is None
    result = contractor_run(
        org,
        dt.date(2026, 3, 13),
        [
            ContractorItem(ravi, D("1500.00"), "Deliveries — February", supplier_invoice_no="RS-7"),
            ContractorItem(lina, D("820.50"), "Bookkeeping — February"),
        ],
        books["bank"],
        books["owner"],
    )
    assert [(r.gross, r.deductions, r.net, r.t4a_box) for r in result.rows] == [
        (D("1500.00"), D("0.00"), D("1500.00"), "048"),
        (D("820.50"), D("0.00"), D("820.50"), "048"),
    ]
    assert result.total == D("2320.50")
    with org_context(org):
        ravi.refresh_from_db()
        contact = ravi.contact
        assert contact is not None and contact.t4a_flag
        assert {"contractor", "supplier"} <= set(contact.roles)
        assert contact.display_name == "Ravi Singh"
        bill = Bill.objects.get(contact=contact)
        assert bill.status == "paid" and bill.total == D("1500.00") and bill.tax_total == 0
        assert BillPayment.objects.get(bill=bill).status == BillPaymentStatus.POSTED
        # no statutory deduction anywhere: contractors never get a pay-run line or item
        assert not PayRunLine.objects.filter(worker__in=[ravi, lina]).exists()
        assert not PayRunItem.objects.filter(line__worker__in=[ravi, lina]).exists()
    sheet = t4a_worksheet(ravi, 2026)
    assert sheet["boxes"] == {"048": D("1500.00")}
    assert [s["date"] for s in sheet["sources"]] == ["2026-03-13"]
    assert t4a_worksheet(lina, 2026)["boxes"] == {"048": D("820.50")}

    # a second payment and the N-08 slip: one T4A per contractor, on the worker (SIN)
    pay_contractor(ravi, dt.date(2026, 4, 10), D("700.00"), books["bank"], books["owner"])
    assert t4a_worksheet(ravi, 2026)["boxes"] == {"048": D("2200.00")}
    build_t4a_slips(slip_year(org))
    with org_context(org):
        slip = Slip.objects.get(worker=ravi, slip_type=SlipType.T4A, is_current=True)
        assert slip.boxes == {"048": "2200.00"} and slip.contact is None
    # the contact is reused, not duplicated
    assert supplier_contact(ravi).pk == contact.pk


def test_mapped_account_and_gst_hst_charged_by_the_contractor(books: dict[str, Any]) -> None:
    from numo9.tax.resolver import code_for

    org, ravi = books["org"], books["ravi"]
    with org_context(org):
        commissions = (
            Account.objects.filter(type=books["expense"].type, deleted_at__isnull=True)
            .exclude(pk=books["expense"].pk)
            .order_by("code")
            .first()
        )
        T4ABoxMapping(organisation=org, account=commissions, box="020").save()
        hst = code_for("purchase.ON.standard", "purchase", dt.date(2026, 5, 1), org)
    row = pay_contractor(
        ravi,
        dt.date(2026, 5, 1),
        D("1000.00"),
        books["bank"],
        books["owner"],
        account=commissions,
        tax_code=hst,
    )
    assert row.gross == row.net == D("1130.00") and row.deductions == 0  # HST paid, not withheld
    assert t4a_worksheet(ravi, 2026)["boxes"] == {"020": D("1000.00")}  # HST excluded


def test_employees_and_bad_amounts_are_refused_all_or_nothing(books: dict[str, Any]) -> None:
    org, ravi, maya = books["org"], books["ravi"], books["maya"]
    with pytest.raises(ValidationError) as refused:
        contractor_run(
            org,
            dt.date(2026, 3, 13),
            [ContractorItem(ravi, D("100.00")), ContractorItem(maya, D("100.00"))],
            books["bank"],
            books["owner"],
        )
    assert refused.value.error_dict["worker"][0].code == "people.contractor_payment.not_contractor"
    with org_context(org):
        assert not Bill.objects.filter(contact__workers=ravi).exists()  # nothing kept
    with pytest.raises(ValidationError) as zero:
        pay_contractor(ravi, dt.date(2026, 3, 13), D("0"), books["bank"], books["owner"])
    assert zero.value.error_dict["amount"][0].code == "people.contractor_payment.amount"
    with pytest.raises(ValidationError) as empty:
        contractor_run(org, dt.date(2026, 3, 13), [], books["bank"], books["owner"])
    assert empty.value.error_dict["items"][0].code == "people.contractor_payment.empty"


def test_reclassified_mid_year_paid_as_contractor_only_from_the_effective_date(
    books: dict[str, Any],
) -> None:
    from numo9.payroll.population import add_worker
    from numo9.payroll.runs import PayRunRefused

    org, maya = books["org"], books["maya"]
    with org_context(org):
        lifecycle.activate(maya)
        draft = classification.start_assessment(maya)
        for code, value in SCENARIOS["Ravi"].items():
            classification.answer(draft, code, value)
        apply_suggestion(draft)
        classification.determine(
            draft,
            "contractor",
            dt.date(2026, 7, 1),
            "New contract for services",
            books["owner"],
            today=dt.date(2026, 7, 1),
        )
    with pytest.raises(ValidationError) as early:
        pay_contractor(maya, dt.date(2026, 6, 26), D("900.00"), books["bank"], books["owner"])
    assert early.value.error_dict["worker"][0].code == "people.contractor_payment.not_contractor"
    row = pay_contractor(maya, dt.date(2026, 7, 10), D("900.00"), books["bank"], books["owner"])
    assert (row.deductions, row.t4a_box) == (D("0.00"), "048")
    assert t4a_worksheet(maya, 2026)["boxes"] == {"048": D("900.00")}
    # and a pay run refuses her from now on (contractors are paid outside pay runs)
    from numo9.payroll.offcycle import create_off_cycle_run

    with org_context(org):
        maya.refresh_from_db()
        run = create_off_cycle_run(
            org, "correction", dt.date(2026, 7, 17), note="Fix", user=books["owner"]
        )
        with pytest.raises(PayRunRefused) as refused:
            add_worker(run, maya)
        assert refused.value.code == "payroll.run.contractor"
