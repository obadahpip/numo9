"""A Quebec registrant for the G-04 QST return tests: the Quebec template chart (QST payable and
QST ITR control accounts), a GST/HST (RT) registration filing quarterly and a QST registration
filing monthly from 1 January 2026, a Quebec and an Ontario customer, a Quebec supplier, an
owner and an assigned practice accountant (the adviser).

``june_qst_books()`` — the worked example of ``docs/specs/qst-return-line-mapping.md`` §4 as
documents, all dated 10 June 2026 (QST period June, GST/HST period Q2):

- INV 1 — 1,000.00 ``sales.QC.standard``: GST 50.00 + QST 99.75;
- INV 2 — 200.00 ``sales.zero_rated``: zero-rated (on line 101, no QST);
- INV 3 — 50.00 ``sales.exempt``: not on the return;
- INV 4 — 300.00 ``sales.ON.standard`` to the Ontario customer: HST 39.00, no QST (not on the
  QST line 101);
- bill B-1 — 400.00 ``purchase.QC.standard``: GST 20.00 + QST 39.90, all claimable;
- bill B-2 — 100.00 ``purchase.QC.standard`` on Meals and entertainment (50 % ITC/ITR):
  QST 9.98, 4.99 claimable (partial %, G-01-T05).

QST lines: 101 = 1,200.00 · 203 = 99.75 · 206 = 44.89 · 209 = 54.86.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.contacts.models import Address, AddressKind
from numo9.ledger.models import Account
from numo9.ledger.template import load_template
from numo9.orgsettings.service import get_settings
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.rbac.models import ApprovalLimit
from numo9.sales.posting import approve as approve_invoice
from numo9.tax.models import FilingPeriod
from numo9.tax.registrations import create_registration
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.bill_helpers import bill
from tests.contact_helpers import contact
from tests.journal_helpers import people
from tests.sales_helpers import draft

TODAY = dt.date(2026, 6, 1)
JAN_1 = dt.date(2026, 1, 1)
JUNE = (dt.date(2026, 6, 1), dt.date(2026, 6, 30))
RT_NUMBER = "123456782RT0001"
QST_NUMBER = "1234567890TQ0001"


def _customer(org: Any, name: str, province: str) -> Any:
    found = contact(org, name, roles=["customer"])
    Address(
        organisation=org,
        contact=found,
        kind=AddressKind.BILLING,
        country="CA",
        province=province,
        city="Montréal" if province == "QC" else "Toronto",
    ).save()
    return found


def quebec_books(
    name: str = "Boulangerie Laval Inc.",
    *,
    qst_start: dt.date = JAN_1,
    qst_frequency: str = "monthly",
    gst_frequency: str = "quarterly",
) -> dict[str, Any]:
    """The Quebec registrant (module docstring); ``gst`` / ``qst`` its registrations."""
    org = Organisation.objects.create(name=name)
    with org_context(org):
        settings = get_settings(org)
        settings.physical_province = "QC"
        settings.save()
    load_template(org, "QC")
    who = people(org)
    with org_context(org):
        ApprovalLimit.objects.create(
            user=who["owner"], doc_type="bill", max_amount=Decimal("100000")
        )
        supplier = contact(org, "Fournitures Saint-Laurent Inc.", roles=["supplier"])
        Address(
            organisation=org,
            contact=supplier,
            kind=AddressKind.BILLING,
            country="CA",
            province="QC",
            city="Montréal",
        ).save()
        customers = {
            "QC": _customer(org, "Épicerie Beaubien", "QC"),
            "ON": _customer(org, "Maple Leaf Supply Ltd.", "ON"),
        }
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
        expense = Account.objects.filter(type="expense", itc_restriction_pct__isnull=True)
        meals = Account.objects.get(itc_restriction_pct=Decimal("50"))
        accounts = {
            role: Account.objects.get(system_role=role)
            for role in ("qst_payable", "qst_itr", "gst_hst_payable", "itc_receivable")
        }
    gst = create_registration(
        org,
        type="rt",
        number=RT_NUMBER,
        effective_from=JAN_1,
        frequency=gst_frequency,
        today=TODAY,
    )
    qst = create_registration(
        org,
        type="qst",
        number=QST_NUMBER,
        effective_from=qst_start,
        frequency=qst_frequency,
        today=TODAY,
    )
    return {
        "org": org,
        "owner": who["owner"],
        "adviser": who["adviser"],
        "supplier": supplier,
        "expense": expense.order_by("code").first(),
        "meals": meals,
        "revenue": revenue,
        "accounts": accounts,
        "sales": {"org": org, "revenue": revenue, "customers": customers},
        "gst": gst,
        "qst": qst,
    }


def period_of(registration: Any, day: dt.date) -> FilingPeriod:
    with org_context(registration.organisation):
        found: FilingPeriod = FilingPeriod.objects.get(
            registration=registration, start__lte=day, end__gte=day
        )
        return found


def sell(
    books: dict[str, Any], amount: str, code: str, day: dt.date, province: str = "QC", **kw: Any
) -> Any:
    """An approved invoice of one line."""
    return approve_invoice(
        draft(books["sales"], [("1", amount, code)], province=province, date=day, **kw),
        books["owner"],
    )


def buy(books: dict[str, Any], amount: str, code: str, day: dt.date, ref: str, **kw: Any) -> Any:
    """An approved bill of one line."""
    return approve_bill(
        bill(books, [("1", amount)], tax=code, date=day, supplier_invoice_no=ref, **kw),
        books["owner"],
    )


def june_qst_books(name: str = "Boulangerie Laval Inc.") -> dict[str, Any]:
    """The June 2026 worked example (module docstring); ``period``: the QST June period."""
    books = quebec_books(name)
    day = dt.date(2026, 6, 10)
    books["invoices"] = [
        sell(books, "1000.00", "sales.QC.standard", day),
        sell(books, "200.00", "sales.zero_rated", day),
        sell(books, "50.00", "sales.exempt", day),
        sell(books, "300.00", "sales.ON.standard", day, province="ON"),
    ]
    books["bills"] = [
        buy(books, "400.00", "purchase.QC.standard", day, "B-1"),
        buy(books, "100.00", "purchase.QC.standard", day, "B-2", account=books["meals"]),
    ]
    books["period"] = period_of(books["qst"], day)
    books["gst_period"] = period_of(books["gst"], day)
    return books
