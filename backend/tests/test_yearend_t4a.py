"""N-08-T09 — T4A aggregator: box 048 fees for services from payments to contractors and T4A-
flagged suppliers (B-01 flag, N-11 treatment, E-02 bills / E-06 payments); other configured boxes.

Acceptance: contractor fixture → T4A 048. Also: cash basis (payments dated in the tax year only;
void payments ignored), GST/HST excluded, partial payments pro-rated, a mapped account goes to its
box (020), the holder is the contractor worker (SIN) or the flagged contact (BN), an employee's
contact is never a T4A, rebuild updates / removes slips, only while the year is open, sources.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger.models import Account
from numo9.purchases.models import BillPaymentStatus
from numo9.tenancy.context import org_context
from numo9.yearend.models import Slip, SlipType, SlipYearStatus, T4ABoxMapping, YearendError
from numo9.yearend.t4a import build_t4a_slips, collect
from tests.ap_aging_helpers import fund, pay_bill
from tests.bill_helpers import bill
from tests.payment_helpers import payment_books
from tests.people_helpers import worker
from tests.yearend_helpers import slip_year

pytestmark = pytest.mark.django_db
D = Decimal


def approved(books: dict[str, Any], lines: list[tuple[str, str]], number: str, **kw: Any) -> Any:
    from numo9.purchases.bill_posting import approve

    return approve(
        bill(
            books, lines, supplier_invoice_no=number, date=kw.pop("date", dt.date(2026, 3, 2)), **kw
        ),
        books["owner"],
    )


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    org = books["org"]
    fund(books, "50000.00", dt.date(2025, 1, 2))
    with org_context(org):
        books["supplier"].t4a_flag = True  # Cedar: a flagged supplier (BN, no worker)
        books["supplier"].save()
        books["commissions"] = (
            Account.objects.filter(type=books["expense"].type, deleted_at__isnull=True)
            .exclude(pk=books["expense"].pk)
            .order_by("code")
            .first()
        )
    # Ravi Singh, a contractor whose B-01 contact is "other" (not flagged: N-11 decides)
    books["ravi"] = worker(
        org,
        legal_first_name="Ravi",
        legal_last_name="Singh",
        email="ravi@x.ca",
        type="contractor",
        contact=books["other"],
    )
    return books


def test_contractor_and_flagged_supplier_get_box_048(books: dict[str, Any]) -> None:
    org = books["org"]
    # Cedar: 4,000.00 + 13 % HST = 4,520.00, paid half in 2026 and half in 2027
    cedar = approved(books, [("1", "4000.00")], "C-1", tax="purchase.ON.standard")
    assert cedar.total == D("4520.00")
    pay_bill(books, cedar, dt.date(2026, 6, 30), "2260.00")
    pay_bill(books, cedar, dt.date(2027, 1, 15), "2260.00")
    # Ravi: two lines, 1,500.00 fees + 500.00 commissions (mapped to box 020), no tax, paid in full
    with org_context(org):
        T4ABoxMapping(organisation=org, account=books["commissions"], box="020").save()
    ravi_bill = approved(books, [("1", "1500.00")], "R-1", supplier="other")
    from numo9.purchases.models import BillLine

    with org_context(org):
        BillLine(
            organisation=org,
            document=ravi_bill,
            position=9,
            description="Commission",
            quantity=D("1"),
            unit_price=D("500.00"),
            net=D("500.00"),
            amount=D("500.00"),
            account=books["commissions"],
        ).save()
    pay_bill(books, ravi_bill, dt.date(2026, 11, 30), "2000.00")
    # a payment made in 2025 is not in 2026
    early = approved(books, [("1", "999.00")], "C-0", date=dt.date(2025, 12, 1))
    pay_bill(books, early, dt.date(2025, 12, 20), "999.00")

    drafts = {d.holder_key: d for d in collect(org, 2026)}
    assert set(drafts) == {f"contact:{books['supplier'].pk}", f"worker:{books['ravi'].pk}"}
    assert drafts[f"contact:{books['supplier'].pk}"].boxes == {"048": D("2000.00")}  # no HST
    assert drafts[f"worker:{books['ravi'].pk}"].boxes == {"048": D("1500.00"), "020": D("500.00")}
    assert collect(org, 2027)[0].boxes == {"048": D("2000.00")}

    year = slip_year(org)
    result = build_t4a_slips(year)
    assert (result.created, result.updated, result.removed) == (2, 0, 0)
    with org_context(org):
        ravi = Slip.objects.get(worker=books["ravi"])
        assert ravi.slip_type == SlipType.T4A and ravi.contact is None
        assert ravi.boxes == {"020": "500.00", "048": "1500.00"}
        assert list(ravi.boxes) == ["020", "048"]  # slip order
        assert {s["box"] for s in ravi.sources} == {"048", "020"}
        assert all(s["type"] == "bill_payment" and s["date"] == "2026-11-30" for s in ravi.sources)
        cedar_slip = Slip.objects.get(contact=books["supplier"])
        assert cedar_slip.boxes == {"048": "2000.00"} and cedar_slip.worker is None
    # rebuilding with nothing changed changes nothing
    assert build_t4a_slips(year).created == build_t4a_slips(year).updated == 0


def test_void_payments_and_employees_are_ignored_and_stale_slips_removed(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    cedar = approved(books, [("1", "800.00")], "C-2")
    payment = pay_bill(books, cedar, dt.date(2026, 5, 1), "800.00")
    year = slip_year(org)
    assert build_t4a_slips(year).created == 1
    with org_context(org):
        payment.status = BillPaymentStatus.VOID
        payment.save(update_fields=["status"])
    result = build_t4a_slips(year)
    assert result.removed == 1 and result.slips == []
    with org_context(org):
        assert Slip.objects.filter(is_current=True, deleted_at__isnull=True).count() == 0
        # an employee's contact (not flagged) is never a T4A
        books["ravi"].type = "employee"
        books["ravi"].save(update_fields=["type"])
    paid = approved(books, [("1", "300.00")], "R-2", supplier="other")
    pay_bill(books, paid, dt.date(2026, 7, 1), "300.00")
    assert collect(org, 2026) == []


def test_partial_payment_is_prorated(books: dict[str, Any]) -> None:
    cedar = approved(books, [("1", "1000.00")], "C-3", tax="purchase.ON.standard")  # 1,130.00
    pay_bill(books, cedar, dt.date(2026, 8, 1), "565.00")
    assert collect(books["org"], 2026)[0].boxes == {"048": D("500.00")}


def test_only_an_open_year_is_rebuilt(books: dict[str, Any]) -> None:
    year = slip_year(books["org"])
    with org_context(books["org"]):
        year.transition(SlipYearStatus.REVIEWED)
    with pytest.raises(YearendError) as error:
        build_t4a_slips(year)
    assert next(iter(error.value.error_dict.values()))[0].code == "yearend.slip_year.locked"


def test_mapping_refuses_non_t4a_boxes(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        for box in ("022", "14", "9999"):
            with pytest.raises(YearendError):
                T4ABoxMapping(organisation=org, account=books["expense"], box=box).save()
