from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the loan register's audit history (FN-01-T16).
FINANCE_AUDIT_TYPES = (
    "finance.Loan",
    "finance.LoanRateChange",
    "finance.LoanFee",
    "finance.LoanEvent",
    "finance.LoanScheduleVersion",
    "finance.LoanScheduleEvent",
    "finance.LoanPosting",
    "finance.FinanceSettings",
    "finance.LenderStatement",
    "finance.SupplierInterest",
)


class FinanceConfig(AppConfig):
    """Finance module (FN-01…FN-05, Quotation §4 ★): the loan register, amortisation schedules,
    automatic loan posting, credit-terms interest and finance reports. FN-01 adds the loan
    register (``Loan`` and its rate changes, fees and events), the account provisioner, the
    disbursement and existing-loan onboarding services and the loans API."""

    name = "numo9.finance"
    label = "finance"
    verbose_name = _("Finance")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES
        from numo9.workspace.saved_views import register_list

        # Saved views of the loans list (FN-01-T13).
        register_list("finance.loans", _("Loans"))

        from numo9.audit.query import register_scope

        # The loan register's history in the audit viewer: ``?scope=finance`` (FN-01-T16).
        register_scope("finance", FINANCE_AUDIT_TYPES)

        # E-07's discount postings go to the mapped discount accounts (FN-04-T11).
        from numo9.ledger.template import DISCOUNT_ACCOUNT_HOOKS

        from .credit_accounts import mapped_discount

        if mapped_discount not in DISCOUNT_ACCOUNT_HOOKS:
            DISCOUNT_ACCOUNT_HOOKS.append(mapped_discount)

        # The default cost-of-forgoing-discount formula of the Formula Registry, re-seeded after
        # every migrate and flush (FN-04-T04; migration 0020 seeds it first).
        from numo9.formulas.seeding import declare

        from .formula_defaults import DEFAULTS as CREDIT_TERMS_DEFAULT_FORMULAS

        declare(*CREDIT_TERMS_DEFAULT_FORMULAS)

        # The finance KPIs: group "finance", data sources, default formulas and KPI specs, re-seeded
        # after every migrate / flush (FN-05-T10; migration 0021 seeds them first).
        from .kpis import register as register_kpis

        register_kpis()

        # The dashboard tile "Loan payments" (FN-03-T17, K-05 widget library).
        from .widget import register as register_widget

        register_widget()

        # The finance reports in the K-01 engine (FN-05-T11).
        # The K-06 management-pack section "Financing" and the finance KPIs' pack section
        # (FN-05-T16).
        from numo9.kpis.pack import register_group_section

        from .kpis import FINANCE
        from .reports import definitions  # noqa: F401 — registers the reports
        from .reports.pack import register as register_pack_section

        register_pack_section()
        register_group_section(FINANCE)

        # The balance sheet presents the current portion of long-term debt (FN-05-T08, K-02 hook).
        from .reports.presentation import register as register_presentation

        register_presentation()

        # The exceptions-engine rule LOAN_SCHEDULE_MISMATCH (FN-03-T12, K-09 registry).
        from . import rules  # noqa: F401
        from .search import register as register_search

        # Loans in the global search: lender, reference, type (FN-01-T15).
        register_search()

        # Rows the tenant-isolation sweep makes for the loan endpoints (FN-01-T03, T11).
        SWEEP_FACTORIES["finance.Loan"] = _sweep_loan
        SWEEP_FACTORIES["finance.LoanRateChange"] = _sweep_rate_change
        SWEEP_FACTORIES["finance.LoanFee"] = _sweep_fee
        SWEEP_FACTORIES["finance.LoanEvent"] = _sweep_event
        # ...and for the schedule endpoints (FN-02-T03, T14).
        SWEEP_FACTORIES["finance.LoanScheduleVersion"] = _sweep_schedule_version
        SWEEP_FACTORIES["finance.LoanScheduleLine"] = _sweep_schedule_line
        # ...and for the posting endpoints (FN-03-T03, T13).
        SWEEP_FACTORIES["finance.LoanPosting"] = _sweep_posting
        SWEEP_FACTORIES["finance.LenderStatement"] = _sweep_lender_statement
        SWEEP_FACTORIES["finance.FinanceSettings"] = _sweep_settings


def _sweep_loan(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import Loan

    with org_context(organisation):
        loan = Loan(
            organisation=organisation,
            reference=f"SWEEP-{Loan._base_manager.count()}",
            principal=Decimal("1000.00"),
            nominal_annual_rate=Decimal("5.0000"),
            term_months=12,
            first_payment_date=dt.date(2026, 12, 1),
        )
        loan.save()
        return loan


def _sweep_rate_change(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import LoanRateChange

    with org_context(organisation):
        row = LoanRateChange(
            organisation=organisation,
            loan=_sweep_loan(organisation),
            effective_date=dt.date(2027, 1, 1),
            new_rate=Decimal("6.0000"),
            reason="Sweep",
        )
        row.save()
        return row


def _sweep_fee(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import LoanFee

    with org_context(organisation):
        row = LoanFee(
            organisation=organisation,
            loan=_sweep_loan(organisation),
            description="Sweep",
            amount=Decimal("10.00"),
            date=dt.date(2026, 11, 1),
        )
        row.save()
        return row


def _sweep_event(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.ledger.models import Account
    from numo9.tenancy.context import org_context

    from .models import LoanEvent

    with org_context(organisation):
        bank = Account(
            organisation=organisation,
            code=f"1{Account._base_manager.filter(organisation=organisation).count():03d}",
            name_i18n={"en-ca": "Sweep bank"},
            subtype="bank",
        )
        bank.save()
        row = LoanEvent(
            organisation=organisation,
            loan=_sweep_loan(organisation),
            kind="draw",
            date=dt.date(2026, 12, 1),
            amount=Decimal("10.00"),
            account=bank,
        )
        row.save()
        return row


def _sweep_schedule_version(organisation: Any) -> Any:
    from numo9.finance.schedule import LoanTerms, blended_schedule

    from .versions import create_version

    loan = _sweep_loan(organisation)
    terms = LoanTerms(
        principal=loan.principal,
        nominal_rate=loan.annual_rate_fraction,
        payments=loan.term_months,
        first_payment_date=loan.first_payment_date,
    )
    return create_version(loan, blended_schedule(terms), "Sweep")


def _sweep_schedule_line(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    version = _sweep_schedule_version(organisation)
    with org_context(organisation):
        return version.lines.order_by("n").first()


def _sweep_posting(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import LoanPosting, PostingKind, PostingStatus

    loan = _sweep_loan(organisation)
    with org_context(organisation):
        row = LoanPosting(
            organisation=organisation,
            loan=loan,
            kind=PostingKind.PAYMENT,
            status=PostingStatus.OVERDUE,
            idempotency_key=f"loan:{loan.public_id}:v1:n1",
            n=1,
            date=dt.date(2026, 12, 1),
        )
        row.save()
        return row


def _sweep_lender_statement(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import LenderStatement

    loan = _sweep_loan(organisation)
    with org_context(organisation):
        row = LenderStatement(
            organisation=organisation,
            loan=loan,
            source="manual",
            statement_date=dt.date(2027, 1, 1),
        )
        row.save()
        return row


def _sweep_settings(organisation: Any) -> Any:
    from .accruals import finance_settings

    return finance_settings(organisation)
