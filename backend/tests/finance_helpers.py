"""Shared fixtures of the FN-01 loan tests: an organisation with the template chart, a lender and
a car loan with its accounts provisioned."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.contacts.models import Contact
from numo9.finance.models import Loan, LoanType
from numo9.finance.provisioning import LoanAccountProvisioner
from numo9.ledger.models import Account
from numo9.ledger.template import load_template
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def chart_org(name: str = "Maple & Pine Supply Co.") -> Organisation:
    org = Organisation.objects.create(name=name)
    load_template(org, "ON")
    return org


def account(org: Organisation, code: str) -> Account:
    with org_context(org):
        found: Account = Account.objects.get(code=code)
        return found


def lender(org: Organisation, name: str = "RBC Royal Bank") -> Contact:
    with org_context(org):
        contact = Contact(organisation=org, display_name=name, roles=["supplier"])
        contact.save()
        return contact


def car_loan(org: Organisation, *, provision: bool = True, **fields: Any) -> Loan:
    values: dict[str, Any] = {
        "type": LoanType.VEHICLE,
        "contact": fields.pop("contact") if "contact" in fields else lender(org),
        "reference": "VL-2026-0418",
        "principal": Decimal("35000.00"),
        "nominal_annual_rate": Decimal("6.99"),
        "term_months": 60,
        "disbursement_date": dt.date(2026, 11, 15),
        "first_payment_date": dt.date(2026, 12, 1),
        "bank_account": account(org, "1010") if "bank_account" not in fields else None,
        **fields,
    }
    with org_context(org):
        loan = Loan(organisation=org, **values)
        loan.full_clean()
        loan.save()
    if provision:
        LoanAccountProvisioner(loan).apply()
        loan.refresh_from_db()
    return loan
