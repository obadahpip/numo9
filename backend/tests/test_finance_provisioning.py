"""FN-01-T06 — ``LoanAccountProvisioner``: preview → confirm of a loan's ledger accounts.

Acceptance: on a fresh organisation the preview lists the accounts to create (a "Loans" parent,
the loan's own liability sub-account with GIFI 3140, interest expense 8710, accrued interest
2629) and changes nothing; confirming creates them, links them to the loan, maps the GIFI codes
and is audited; a second loan reuses the parent and shared accounts. With the template chart the
2700 Bank loan account becomes the parent (no postings) and 6050 Interest expense is reused; a
parent with postings is not used. Shareholder, line-of-credit and lent loans get their own GIFI.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.contacts.models import Contact
from numo9.finance.models import Loan, LoanType
from numo9.finance.provisioning import LoanAccountProvisioner
from numo9.ledger.models import Account
from numo9.ledger.template import load_template
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Fresh Goods Ltd.")


def new_loan(org: Organisation, lender: str = "RBC Royal Bank", **fields: Any) -> Loan:
    with org_context(org):
        contact = Contact(organisation=org, display_name=lender, roles=["supplier"])
        contact.save()
        loan = Loan(
            organisation=org,
            type=fields.pop("type", LoanType.VEHICLE),
            contact=contact,
            principal=Decimal("35000.00"),
            nominal_annual_rate=Decimal("6.99"),
            term_months=60,
            first_payment_date=dt.date(2026, 12, 1),
            **fields,
        )
        loan.save()
        return loan


def parent_code(account: Account) -> str | None:
    return account.parent.code if account.parent is not None else None


def shape(loan: Loan) -> list[tuple[str, str, str, str, str, str]]:
    return [
        (p.role, p.action, p.code, p.name, p.gifi, p.parent_code)
        for p in LoanAccountProvisioner(loan).preview()
    ]


def test_fresh_org_preview_then_confirm_then_reuse(org: Organisation) -> None:
    loan = new_loan(org)
    assert shape(loan) == [
        ("parent", "create", "2690", "Loans", "3140", ""),
        ("loan", "create", "2691", "Vehicle loan — RBC Royal Bank", "3140", "2690"),
        ("interest", "create", "6050", "Interest expense", "8710", ""),
        ("accrued_interest", "create", "2630", "Accrued interest payable", "2629", ""),
    ]
    assert LoanAccountProvisioner(loan).needs_confirmation()
    with org_context(org):
        assert Account.objects.count() == 0  # the preview changed nothing

    accounts = LoanAccountProvisioner(loan).apply()
    loan.refresh_from_db()
    with org_context(org):
        liability = Account.objects.get(code="2691")
        assert (liability.type, liability.subtype, liability.gifi_id, parent_code(liability)) == (
            "liability",
            "non_current_liability",
            "3140",
            "2690",
        )
        assert Account.objects.get(code="6050").gifi_id == "8710"
        assert Account.objects.get(code="2630").gifi_id == "2629"
        event = AuditEvent.objects.get(action="finance.loan.accounts_provisioned")
    assert loan.loan_account == accounts["loan"] == liability
    assert loan.interest_account.code == "6050"
    assert loan.accrued_interest_account.code == "2630"
    assert [c["code"] for c in event.meta["created"]] == ["2690", "2691", "6050", "2630"]

    second = new_loan(org, lender="BDC", type=LoanType.EQUIPMENT)
    assert shape(second) == [
        ("loan", "create", "2692", "Equipment loan — BDC", "3140", "2690"),
        ("interest", "existing", "6050", "Interest expense", "8710", ""),
        ("accrued_interest", "existing", "2630", "Accrued interest payable", "2629", ""),
    ]
    LoanAccountProvisioner(second).apply()
    assert shape(second)[0][:3] == ("loan", "existing", "2692")
    assert not LoanAccountProvisioner(second).needs_confirmation()


def test_template_chart_uses_bank_loan_as_parent_and_existing_interest(org: Organisation) -> None:
    load_template(org, "ON")
    loan = new_loan(org)
    rows = shape(loan)
    assert rows[0] == ("loan", "create", "2701", "Vehicle loan — RBC Royal Bank", "3140", "2700")
    assert rows[1][:3] == ("interest", "existing", "6050")
    assert rows[2][:2] == ("accrued_interest", "create")
    LoanAccountProvisioner(loan).apply()
    with org_context(org):
        assert parent_code(Account.objects.get(code="2701")) == "2700"


def test_a_parent_with_postings_is_not_used(org: Organisation) -> None:
    from numo9.ledger.services import post_journal
    from tests.journal_helpers import pay

    load_template(org, "ON")
    with org_context(org):
        bank_loan = Account.objects.get(code="2700")
        cash = Account.objects.get(code="1000")
        post_journal(pay(cash, bank_loan, "100.00"), organisation=org, user=None)
    rows = shape(new_loan(org))
    assert rows[0][:5] == ("parent", "create", "2690", "Loans", "3140")
    assert rows[1][2] == "2691" and rows[1][5] == "2690"


@pytest.mark.parametrize(
    ("fields", "parent", "loan_row"),
    [
        (
            {"type": LoanType.SHAREHOLDER},
            ("parent", "create", "2610", "Shareholder loans", "2780", ""),
            ("loan", "create", "2611", "Shareholder loan — RBC Royal Bank", "2780", "2610"),
        ),
        (
            {"type": LoanType.LINE_OF_CREDIT},
            ("parent", "create", "2460", "Lines of credit", "2701", ""),
            ("loan", "create", "2461", "Line of credit — RBC Royal Bank", "2701", "2460"),
        ),
        (
            {"type": LoanType.TERM, "direction": "lent"},
            ("parent", "create", "1850", "Loans receivable", "2360", ""),
            ("loan", "create", "1851", "Term loan — RBC Royal Bank", "2360", "1850"),
        ),
        (
            {"type": LoanType.SHAREHOLDER, "direction": "lent"},
            ("parent", "create", "1350", "Loans to shareholders", "1300", ""),
            ("loan", "create", "1351", "Shareholder loan — RBC Royal Bank", "1300", "1350"),
        ),
    ],
)
def test_kinds_get_their_gifi(
    org: Organisation, fields: dict[str, Any], parent: tuple[str, ...], loan_row: tuple[str, ...]
) -> None:
    loan = new_loan(org, **fields)
    rows = shape(loan)
    assert rows[0] == parent and rows[1] == loan_row
    LoanAccountProvisioner(loan).apply()
    loan.refresh_from_db()
    with org_context(org):
        loan.full_clean()  # the linked accounts fit the direction (FN-01-T05)
    if loan.direction == "lent":
        assert (loan.interest_account.gifi_id, loan.accrued_interest_account.gifi_id) == (
            "8094",
            "1067",
        )


def test_a_mortgage_goes_under_mortgages_with_gifi_3141(org: Organisation) -> None:
    load_template(org, "ON")
    rows = shape(new_loan(org, lender="Desjardins", type=LoanType.MORTGAGE))
    assert rows[0] == ("loan", "create", "2711", "Mortgage — Desjardins", "3141", "2710")


def test_chosen_accounts_are_kept(org: Organisation) -> None:
    load_template(org, "ON")
    with org_context(org):
        chosen = Account.objects.get(code="2700")
    loan = new_loan(org, loan_account=chosen)
    rows = shape(loan)
    assert rows[0] == ("loan", "existing", "2700", "Bank loan", "3143", "")
    LoanAccountProvisioner(loan).apply()
    loan.refresh_from_db()
    assert loan.loan_account == chosen


def test_a_taken_code_moves_to_the_next_free_number(org: Organisation) -> None:
    with org_context(org):
        Account(
            organisation=org, code="2690", name_i18n={"en-ca": "Other"}, subtype="current_liability"
        ).save()
        Account(
            organisation=org,
            code="2691",
            name_i18n={"en-ca": "Other 2"},
            subtype="current_liability",
        ).save()
    rows = shape(new_loan(org))
    assert rows[0][:3] == ("parent", "create", "2692")
    assert rows[1][2:] == ("2693", "Vehicle loan — RBC Royal Bank", "3140", "2692")
