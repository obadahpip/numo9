"""The loan tie-out fixture (FN-03-T12): one organisation whose car loan (35,000.00 at 6.99 % for
60 monthly payments from 1 Dec 2026) went through every FN-03 path — disbursed, activated, payments
1–3 posted by the daily job, payment 4 confirmed from an imported bank line with 50.00 of extra
principal (a new schedule version), the 31 Mar 2027 accrual posted and reversed — for
``manage.py tieout_loans --load``. A new organisation each run (named with a counter)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction


@transaction.atomic
def load_fixture(*, inject_mismatch: bool = False) -> Any:
    from numo9.accounts.models import User
    from numo9.banking.models import StatementImport, StatementLine
    from numo9.banking.services import attach_bank_account
    from numo9.banking.statements.mappings import builtin, ensure_builtin_mappings
    from numo9.banking.statements.service import commit_import
    from numo9.banking.statements.source import FileStatementSource
    from numo9.contacts.models import Contact
    from numo9.ledger.models import Account
    from numo9.ledger.reversals import post_due_reversals
    from numo9.ledger.services import post_journal
    from numo9.ledger.template import load_template
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation, OrganisationMember

    from .accruals import post_accrual
    from .bank_confirm import Difference, confirm_bank_match
    from .bank_match import from_statement_line
    from .disbursement import disburse
    from .jobs import post_due
    from .models import Loan, LoanType, PostingMode
    from .provisioning import LoanAccountProvisioner
    from .schedules import ensure_schedule
    from .status import activate

    count = Organisation.objects.filter(name__startswith="Loan tie-out fixture").count()
    org = Organisation.objects.create(name=f"Loan tie-out fixture {count + 1}")
    owner = User.objects.create_user(f"loans{count + 1}-{org.pk}@fixture.numo9.test", name="Owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    with org_context(org):
        load_template(org, "ON")
        chequing = Account.objects.get(code="1010")
        lender = Contact(organisation=org, display_name="RBC Royal Bank", roles=["supplier"])
        lender.save()
        loan = Loan(
            organisation=org,
            type=LoanType.VEHICLE,
            contact=lender,
            reference="VL-2026-0418",
            principal=Decimal("35000.00"),
            nominal_annual_rate=Decimal("6.99"),
            term_months=60,
            disbursement_date=dt.date(2026, 11, 15),
            first_payment_date=dt.date(2026, 12, 1),
            bank_account=chequing,
            posting_mode=PostingMode.AUTO,
        )
        loan.full_clean()
        loan.save()
    LoanAccountProvisioner(loan).apply()
    loan.refresh_from_db()
    disburse(loan, not_duplicate=True)
    loan.refresh_from_db()
    activate(loan)
    loan.refresh_from_db()
    ensure_schedule(loan)
    post_due(org, dt.date(2027, 2, 15))  # payments 1–3 by the daily job
    with org_context(org):
        Loan._base_manager.filter(pk=loan.pk).update(posting_mode=PostingMode.BANK_MATCH)
    loan.refresh_from_db()
    bank = attach_bank_account(chequing, type="chequing", display_name="RBC Chequing")
    with org_context(org):
        bank.is_reconciled_tracking = True
        bank.save()
        generic = builtin(ensure_builtin_mappings(org), "generic")
        batch = StatementImport.objects.create(
            organisation=org, bank_account=bank, file_name="rbc.csv"
        )
        body = b"Date,Description,Amount\n2027-03-01,RBC LOAN PMT 0418,-742.88\n"
        commit_import(batch, FileStatementSource(body, "rbc.csv", generic.layout()))  # type: ignore[union-attr]
        line = StatementLine.objects.get(statement_import=batch)
    confirm_bank_match(loan, 4, from_statement_line(line), difference=Difference.EXTRA)
    post_accrual(loan, dt.date(2027, 3, 31))
    post_due_reversals(dt.datetime(2027, 4, 1, 12, tzinfo=dt.UTC))
    if inject_mismatch:
        with org_context(org):
            post_journal(
                JournalSpec(
                    date=dt.date(2027, 3, 15),
                    narration="Canary: 0.01 to the loan account",
                    lines=(
                        LineSpec(loan.loan_account, debit=Decimal("0.01")),
                        LineSpec(chequing, credit=Decimal("0.01")),
                    ),
                ),
                organisation=org,
                user=None,
            )
    return org
