"""Finance KPIs (FN-05-T10): the ``finance`` group of the Management KPIs (H-13 registration API,
``docs/analytics/kpis.md``), its data sources and its seven Numo9 default formulas.

**Group** ``finance`` — "Finance", gated by the feature key ``finance.reports.read`` (Finance
product), sections Leverage, Debt service, Credit terms.

**Data sources** (registered in the fixed catalogue ``numo9.kpis.sources``; one reviewed resolver
each, no free SQL; the period's organisation, in the context's book):

=========================  ====  =============================================================
code                       unit  definition
=========================  ====  =============================================================
``total_debt``             CAD   Σ closing balance of the borrowed loans at the period end (loan
                                 continuity, FN-05-T03)
``current_debt``           CAD   Σ current portion of the borrowed loans at the period end
``average_debt``           CAD   (Σ borrowed loans' opening the day before the period + Σ
                                 closing) ÷ 2
``equity``                 CAD   total equity at the period end: Σ asset balances − Σ liability
                                 balances (equity accounts, retained and current-year earnings)
``interest_expense``       CAD   net movement (debits − credits) of the interest expense accounts
                                 (borrowed loans' interest accounts, credit-terms interest expense
                                 and penalty accounts — the interest report's expense section)
``ebitda``                 CAD   net income + income taxes + amortization (sub-type
                                 ``amortisation``) + interest expense of the period
``debt_service``           CAD   principal (extra included) + interest of the borrowed loans'
                                 payment and statement-interest postings posted in the period
``discounts_captured``     CAD   discounts taken on bills paid in the period (FN-04)
``discounts_available``    CAD   discounts captured + missed in the period (FN-04)
``missed_discount_rate``   ratio discount rate of the bills whose discount was missed in the
                                 period, weighted by the discount missed (2 % → 0.02); n/a when
                                 nothing was missed
``missed_credit_days``     days  days from the end of their discount window to their due date,
                                 weighted the same way
=========================  ====  =============================================================

**KPIs** (formula key = KPI key, Numo9 default until the client's finance KPIs are approved —
``docs/analytics/client-kpis.md``):

=====================================  ===============================  ==========  =========
KPI                                    formula                          unit        direction
=====================================  ===============================  ==========  =========
``kpi.finance.debt_to_equity``         ``TD / E``                       × · 2       lower
``kpi.finance.current_portion_ratio_pct``  ``CD / TD * 100``            % · 1       lower
``kpi.finance.average_cost_of_debt_pct``   ``IE / AD * 365 / N * 100``  % · 2       lower
``kpi.finance.dscr``                   ``EB / DS``                      × · 2       higher
``kpi.finance.interest_coverage``      ``EB / IE``                      × · 1       higher
``kpi.finance.discounts_captured_pct`` ``DC / DA * 100``                % · 1       higher
``kpi.finance.forgone_discount_cost_pct``  ``(d / (1 - d)) * (365 / W) * 100``  % · 1  lower
=====================================  ===============================  ==========  =========

Seeded by migration ``finance 0021`` and re-seeded after every migrate / flush
(``FinanceConfig.ready`` declares the formulas and the specs).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Max, Sum
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, gettext_noop

from numo9.formulas.seeding import DefaultFormula
from numo9.kpis.registry import KpiGroup, KpiSpec, declare_group
from numo9.kpis.sources import KpiDataSource, SourceContext, SourceValue, chart, pnl_batch

FINANCE = "finance"
FEATURE = "finance.reports.read"
ZERO = Decimal("0.00")

GROUP = KpiGroup(
    FINANCE,
    gettext_lazy("Finance"),
    FEATURE,
    (
        ("leverage", gettext_lazy("Leverage")),
        ("debt_service", gettext_lazy("Debt service")),
        ("credit_terms", gettext_lazy("Credit terms")),
    ),
)


# ---- data sources --------------------------------------------------------------------------------


def _continuity(ctx: SourceContext) -> Any:
    from .reports.continuity import continuity

    return ctx.memo(
        "finance.continuity", lambda: continuity(ctx.organisation, ctx.start, ctx.end, ctx.book)
    )


def _total_debt(ctx: SourceContext) -> SourceValue:
    return SourceValue(_continuity(ctx).total("borrowed", "closing"))


def _current_debt(ctx: SourceContext) -> SourceValue:
    return SourceValue(_continuity(ctx).total("borrowed", "current"))


def _average_debt(ctx: SourceContext) -> SourceValue:
    found = _continuity(ctx)
    opening, closing = found.total("borrowed", "opening"), found.total("borrowed", "closing")
    return SourceValue((opening + closing) / 2)


def _equity(ctx: SourceContext) -> SourceValue:
    from numo9.ledger.balances import balances

    types = {pk: kind for pk, _parent, kind, _subtype, _code in chart(ctx)}
    found = balances(ctx.book, as_of=ctx.end, organisation=ctx.organisation)
    total = sum(
        (value for pk, value in found.items() if types.get(pk) in ("asset", "liability")), ZERO
    )
    return SourceValue(total)


def _interest_accounts(ctx: SourceContext) -> list[int]:
    def compute() -> list[int]:
        from .reports.continuity import report_loans
        from .reports.interest import EXPENSE, interest_accounts

        loans = report_loans(ctx.organisation, ctx.end)
        return [a.pk for a in interest_accounts(ctx.organisation, loans)[EXPENSE]]

    found: list[int] = ctx.memo("finance.interest_accounts", compute)
    return found


def _movement(ctx: SourceContext, ids: list[int]) -> Decimal:
    from numo9.ledger.balances import totals

    if not ids:
        return ZERO
    found = totals(
        ctx.book, date_from=ctx.start, as_of=ctx.end, accounts=ids, organisation=ctx.organisation
    )
    return sum((d - c for d, c in found.values()), ZERO)


def _interest_expense(ctx: SourceContext) -> SourceValue:
    return SourceValue(_movement(ctx, _interest_accounts(ctx)))


def _ebitda(ctx: SourceContext) -> SourceValue:
    from numo9.reports.statements import PNL_SECTIONS

    pnl_batch(ctx, [(ctx.start, ctx.end)])
    sections: dict[str, Decimal] = ctx.shared["pnl"][(ctx.start, ctx.end)]
    income = ZERO
    for key, _name, _subtypes, sign in PNL_SECTIONS:
        figure = sections.get(key, ZERO)
        income += figure if sign < 0 else -figure
    amortisation = [pk for pk, _p, _k, subtype, _c in chart(ctx) if subtype == "amortisation"]
    taxes = sections.get("income_taxes", ZERO)
    interest = ctx.value("interest_expense").value or ZERO
    return SourceValue(income + taxes + _movement(ctx, amortisation) + interest)


def _debt_service(ctx: SourceContext) -> SourceValue:
    from numo9.ledger.models import JournalStatus

    from .models import LoanDirection, LoanPosting, PostingKind, PostingStatus

    found = LoanPosting._base_manager.filter(
        organisation_id=ctx.organisation.pk,
        loan__direction=LoanDirection.BORROWED,
        kind__in=(PostingKind.PAYMENT, PostingKind.STATEMENT_INTEREST),
        status=PostingStatus.POSTED,
        entry__status=JournalStatus.POSTED,
        entry__date__gte=ctx.start,
        entry__date__lte=ctx.end,
    ).aggregate(principal=Sum("principal"), extra=Sum("extra"), interest=Sum("interest"))
    return SourceValue(sum((Decimal(v or ZERO) for v in found.values()), ZERO))


def _discounts(ctx: SourceContext) -> Any:
    from .discount_analytics import PURCHASE, discount_analytics

    return ctx.memo(
        "finance.discounts",
        lambda: discount_analytics(ctx.organisation, PURCHASE, ctx.start, ctx.end),
    )


def _missed(ctx: SourceContext) -> tuple[Decimal, Decimal, Decimal]:
    """(Σ missed, Σ missed × rate, Σ missed × credit days) over the bills whose discount window
    ended in the period and was missed."""

    def compute() -> tuple[Decimal, Decimal, Decimal]:
        from numo9.documents.discount_report import PURCHASE, discount_report
        from numo9.purchases.models import Bill

        rows = discount_report(ctx.organisation, PURCHASE, ctx.start, ctx.end).missed_rows
        if not rows:
            return ZERO, ZERO, ZERO
        found = Bill.objects.filter(public_id__in=[r.document_id for r in rows])
        bills = {str(b.public_id): b for b in found.select_related("terms")}
        weight = rate = days = ZERO
        for row in rows:
            bill = bills.get(row.document_id)
            if bill is None or bill.terms is None or row.until is None or bill.due_date is None:
                continue
            credit = Decimal((bill.due_date - row.until).days)
            if credit <= 0:
                continue
            weight += row.missed
            rate += row.missed * Decimal(bill.terms.discount_pct) / 100
            days += row.missed * credit
        return weight, rate, days

    found: tuple[Decimal, Decimal, Decimal] = ctx.memo("finance.missed", compute)
    return found


def _no_missed() -> SourceValue:
    message = _("No early-payment discount was missed in the period.")
    return SourceValue(None, "finance.no_missed_discounts", message)


def _missed_rate(ctx: SourceContext) -> SourceValue:
    weight, rate, _days = _missed(ctx)
    return _no_missed() if weight <= 0 else SourceValue(rate / weight)


def _missed_days(ctx: SourceContext) -> SourceValue:
    weight, _rate, days = _missed(ctx)
    return _no_missed() if weight <= 0 else SourceValue(days / weight)


def _href(slug: str, *, as_of: bool = False) -> Any:
    def link(ctx: SourceContext) -> str:
        org = ctx.organisation.public_id
        if as_of:
            return f"/o/{org}/reports/{slug}?as_of={ctx.end.isoformat()}"
        return (
            f"/o/{org}/reports/{slug}?preset=custom&date_from={ctx.start.isoformat()}"
            f"&date_to={ctx.end.isoformat()}&book={ctx.book}"
        )

    return link


CONTINUITY, INTEREST, CREDIT_TERMS = "loan-continuity", "interest-by-loan", "credit-terms-report"

SOURCES: tuple[KpiDataSource, ...] = (
    KpiDataSource(
        "total_debt",
        gettext_lazy("Total debt"),
        gettext_lazy("Closing balance of the borrowed loans at the period end."),
        "CAD",
        _total_debt,
        _href(CONTINUITY),
    ),
    KpiDataSource(
        "current_debt",
        gettext_lazy("Current portion of debt"),
        gettext_lazy("Principal of the borrowed loans due within 12 months of the period end."),
        "CAD",
        _current_debt,
        _href(CONTINUITY),
    ),
    KpiDataSource(
        "average_debt",
        gettext_lazy("Average debt"),
        gettext_lazy("Borrowed loans' balance before the period plus at its end, divided by 2."),
        "CAD",
        _average_debt,
        _href(CONTINUITY),
    ),
    KpiDataSource(
        "equity",
        gettext_lazy("Equity"),
        gettext_lazy("Total equity at the period end (assets less liabilities)."),
        "CAD",
        _equity,
    ),
    KpiDataSource(
        "interest_expense",
        gettext_lazy("Interest expense"),
        gettext_lazy("Net movement of the interest expense accounts (loans and credit terms)."),
        "CAD",
        _interest_expense,
        _href(INTEREST),
    ),
    KpiDataSource(
        "ebitda",
        gettext_lazy("EBITDA"),
        gettext_lazy("Net income plus income taxes, amortization and interest expense."),
        "CAD",
        _ebitda,
    ),
    KpiDataSource(
        "debt_service",
        gettext_lazy("Debt service"),
        gettext_lazy("Principal and interest of the loan payments posted in the period."),
        "CAD",
        _debt_service,
        _href(INTEREST),
    ),
    KpiDataSource(
        "discounts_captured",
        gettext_lazy("Discounts captured"),
        gettext_lazy("Early-payment discounts taken on bills paid in the period."),
        "CAD",
        lambda ctx: SourceValue(_discounts(ctx).captured),
        _href(CREDIT_TERMS),
    ),
    KpiDataSource(
        "discounts_available",
        gettext_lazy("Discounts available"),
        gettext_lazy("Discounts captured plus discounts missed in the period."),
        "CAD",
        lambda ctx: SourceValue(_discounts(ctx).captured + _discounts(ctx).missed),
        _href(CREDIT_TERMS),
    ),
    KpiDataSource(
        "missed_discount_rate",
        gettext_lazy("Discount rate missed"),
        gettext_lazy("Average discount rate of the bills whose discount was missed."),
        "ratio",
        _missed_rate,
        _href(CREDIT_TERMS),
    ),
    KpiDataSource(
        "missed_credit_days",
        gettext_lazy("Extra days of credit"),
        gettext_lazy("Average days from the end of the missed discount window to the due date."),
        "days",
        _missed_days,
        _href(CREDIT_TERMS),
    ),
)


# ---- formulas and KPIs ---------------------------------------------------------------------------

#: Sample inputs of the dry run (a plausible quarter of a small business with loans).
SAMPLES = {
    "TD": "218064.33", "E": "153566.43", "CD": "100471.40", "IE": "3018.48", "AD": "220241.74",
    "N": "90", "EB": "19016.40", "DS": "18666.26", "DC": "1284.50", "DA": "1696.80",
    "d": "0.02", "W": "20",
}  # fmt: skip
LABELS = {
    "TD": ("Total debt", "CAD", "total_debt"),
    "E": ("Equity", "CAD", "equity"),
    "CD": ("Current portion of debt", "CAD", "current_debt"),
    "IE": ("Interest expense", "CAD", "interest_expense"),
    "AD": ("Average debt", "CAD", "average_debt"),
    "N": ("Days in the period", "days", "days"),
    "EB": ("EBITDA", "CAD", "ebitda"),
    "DS": ("Debt service", "CAD", "debt_service"),
    "DC": ("Discounts captured", "CAD", "discounts_captured"),
    "DA": ("Discounts available", "CAD", "discounts_available"),
    "d": ("Discount rate missed", "ratio", "missed_discount_rate"),
    "W": ("Extra days of credit", "days", "missed_credit_days"),
}
UP, DOWN = "higher_better", "lower_better"


def _kpi(
    name: str,
    section: str,
    position: int,
    title: str,
    description: str,
    expression: str,
    inputs: tuple[str, ...],
    unit: str,
    decimals: int,
    direction: str,
    output_unit: str,
) -> tuple[DefaultFormula, KpiSpec]:
    key = f"kpi.{FINANCE}.{name}"
    formula = DefaultFormula(
        key=key,
        name=title,
        description=description,
        expression=expression,
        inputs=[
            {"name": i, "label": LABELS[i][0], "unit": LABELS[i][1], "sample": SAMPLES[i]}
            for i in inputs
        ],
        output_unit=output_unit,
    )
    spec = KpiSpec(
        key=key,
        group=FINANCE,
        section=section,
        name=title,
        description=description,
        formula_key=key,
        bindings={i: LABELS[i][2] for i in inputs},
        unit=unit,
        decimals=decimals,
        direction=direction,
        position=position,
    )
    return formula, spec


STARTER: tuple[tuple[DefaultFormula, KpiSpec], ...] = (
    _kpi(
        "debt_to_equity", "leverage", 10, gettext_noop("Debt-to-equity"),
        gettext_noop("Total debt ÷ equity at the period end."),
        "TD / E", ("TD", "E"), "ratio", 2, DOWN, "ratio",
    ),
    _kpi(
        "current_portion_ratio_pct", "leverage", 20, gettext_noop("Current portion ratio"),
        gettext_noop("Debt due within 12 months ÷ total debt, as a percentage."),
        "CD / TD * 100", ("CD", "TD"), "percent", 1, DOWN, "%",
    ),
    _kpi(
        "average_cost_of_debt_pct", "leverage", 30, gettext_noop("Average cost of debt"),
        gettext_noop("Interest expense ÷ average debt, annualised (× 365 ÷ days), as a "
                     "percentage."),
        "IE / AD * 365 / N * 100", ("IE", "AD", "N"), "percent", 2, DOWN, "%",
    ),
    _kpi(
        "dscr", "debt_service", 40, gettext_noop("Debt-service coverage"),
        gettext_noop("EBITDA ÷ principal and interest paid on loans in the period."),
        "EB / DS", ("EB", "DS"), "ratio", 2, UP, "ratio",
    ),
    _kpi(
        "interest_coverage", "debt_service", 50, gettext_noop("Interest coverage"),
        gettext_noop("EBITDA ÷ interest expense."),
        "EB / IE", ("EB", "IE"), "ratio", 1, UP, "ratio",
    ),
    _kpi(
        "discounts_captured_pct", "credit_terms", 60, gettext_noop("Discounts captured"),
        gettext_noop("Early-payment discounts taken ÷ discounts offered, as a percentage."),
        "DC / DA * 100", ("DC", "DA"), "percent", 1, UP, "%",
    ),
    _kpi(
        "forgone_discount_cost_pct", "credit_terms", 70, gettext_noop("Cost of forgone discounts"),
        gettext_noop("Effective annual cost of the discounts missed: (d ÷ (1 − d)) × (365 ÷ extra "
                     "days of credit), as a percentage."),
        "(d / (1 - d)) * (365 / W) * 100", ("d", "W"), "percent", 1, DOWN, "%/year",
    ),
)  # fmt: skip

FORMULAS = tuple(formula for formula, _spec in STARTER)
SPECS = tuple(spec for _formula, spec in STARTER)


def register_sources() -> None:
    from numo9.kpis.sources import register_source

    for source in SOURCES:
        register_source(source)


def data_version_part(organisation: Any) -> Any:
    """What the finance figures read besides the ledger: the loans' schedule versions (the
    current portion follows a recalculation that posts nothing)."""
    from .models import LoanScheduleVersion

    found = LoanScheduleVersion._base_manager.filter(organisation_id=organisation.pk).aggregate(
        m=Max("updated_at")
    )["m"]
    return found.isoformat() if isinstance(found, dt.datetime) else found


WIDGET = "finance_kpis"
#: The widget's KPIs unless the person chose others.
WIDGET_KPIS = (
    "kpi.finance.debt_to_equity",
    "kpi.finance.dscr",
    "kpi.finance.interest_coverage",
    "kpi.finance.discounts_captured_pct",
)


def finance_kpis_widget(
    organisation: Any, user: Any, settings: dict[str, Any], today: dt.date
) -> dict[str, Any]:
    """The K-05 widget "Finance KPIs" (FN-05-T13): H-13's "Management KPIs" service on the finance
    group — up to four KPIs, month or year to date, with their threshold status and the link."""
    from numo9.kpis.widget import management_kpis

    chosen = {"kpis": list(WIDGET_KPIS), **settings, "group": FINANCE}
    return management_kpis(organisation, user, chosen, today)


def register_widget() -> None:
    from numo9.dashboard.data import register_service
    from numo9.dashboard.widgets import LIBRARY, WidgetType
    from numo9.kpis.widget import _kpis, _period

    LIBRARY[WIDGET] = WidgetType(
        WIDGET,
        gettext_lazy("Finance KPIs"),
        gettext_lazy("Up to four finance KPIs (debt, coverage, discounts), month or year to date."),
        FEATURE,
        {"period": ("mtd", _period), "kpis": (None, _kpis)},
    )
    register_service(WIDGET, finance_kpis_widget)


def register() -> None:
    """Declare the group, its sources, default formulas and KPI specs (``FinanceConfig.ready``)."""
    from numo9.formulas.seeding import declare
    from numo9.kpis.evaluation import VERSION_PARTS
    from numo9.kpis.registry import declare_kpis
    from numo9.kpis.sources import register_catalogue

    # Finance is ready before numo9.kpis (INSTALLED_APPS order): the H-13 catalogue (``days``)
    # is registered first — register_source is idempotent.
    register_catalogue()
    declare_group(GROUP)
    register_sources()
    if data_version_part not in VERSION_PARTS:
        VERSION_PARTS.append(data_version_part)
    register_widget()  # FN-05-T13
    declare(*FORMULAS)
    declare_kpis(*SPECS)


__all__ = ["FEATURE", "FINANCE", "FORMULAS", "GROUP", "SOURCES", "SPECS", "register"]
