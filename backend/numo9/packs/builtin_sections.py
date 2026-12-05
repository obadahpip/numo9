"""K-06's own section types (K-06-T02), registered in the section registry on start-up.

- ``report`` — any of the engine's reports suited to a pack (``PACK_REPORTS``: P&L, balance
  sheet, cash flow, retained earnings, trial balance, aged receivables / payables, budget vs actual,
  book reconciliation), run for the pack's period and book through the K-01 runner
  (``report_body``: the same figures as the screen and the exports). The run's ``date_from`` /
  ``date_to`` fill the report's period, ``as_of`` takes ``date_to``, ``book`` the pack's book when
  the report has one. Options: ``report`` (required) and ``budget`` (budget vs actual: the budget's
  name; empty = the approved budget of the year);
- ``kpis`` — key figures of the period from the ledger in the pack's book: revenue, expenses, net
  income, cash and bank, receivables, payables, current ratio;
- ``commentary`` — the adviser's text (``text``, paragraphs separated by blank lines).

The engagement report section joins them with the templates (K-06-T05). Other apps register
their own types (``numo9.packs.sections``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .sections import OptionSpec, SectionContent, SectionContext, SectionType, register_section

ZERO = Decimal("0.00")

#: The reports a pack may include, in palette order.
PACK_REPORTS: tuple[str, ...] = (
    "profit_and_loss",
    "balance_sheet",
    "cash_flow",
    "retained_earnings",
    "trial_balance",
    "aged_receivables_summary",
    "aged_payables_summary",
    "budget_vs_actual",
    "book_reconciliation",
)


def report_params(report: Any, params: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """The pack's period and book as the report's own parameters."""
    names = {spec.name: spec for spec in report.params}
    raw: dict[str, Any] = {}
    date_from: dt.date = params["date_from"]
    date_to: dt.date = params["date_to"]
    if "date_from" in names:
        raw["date_from"] = date_from.isoformat()
    if "date_to" in names:
        raw["date_to"] = date_to.isoformat()
    if "as_of" in names:
        raw["as_of"] = date_to.isoformat()
    book = names.get("book")
    if book is not None and params.get("book") in book.choices:
        raw["book"] = params["book"]
    for key, value in extra.items():
        if key in names and value not in (None, ""):
            raw[key] = value
    return raw


def render_report(context: SectionContext) -> SectionContent:
    from numo9.reports.engine import registry
    from numo9.reports.runner import report_body

    report = registry.get(context.options["report"])
    body = report_body(
        context.organisation,
        report,
        report_params(report, context.params, {"budget": context.options.get("budget")}),
        today=timezone.localdate(),
        language=context.language,
    )
    title = str(body.get("header", {}).get("title") or report.name)
    return SectionContent("report", title, body)


CURRENT_ASSETS = frozenset({"current_asset", "bank", "inventory", "prepayment"})
CURRENT_LIABILITIES = frozenset({"current_liability", "sales_tax_control", "payroll_liability"})


def render_kpis(context: SectionContext) -> SectionContent:
    from numo9.ledger.balances import balances
    from numo9.ledger.models import Account, AccountSubtype, AccountType, SystemRole

    org = context.organisation
    book = context.params["book"]
    start: dt.date = context.params["date_from"]
    end: dt.date = context.params["date_to"]
    rows = list(
        Account._base_manager.filter(organisation=org).values_list(
            "pk", "type", "subtype", "system_role"
        )
    )
    period = balances(book, date_from=start, as_of=end, organisation=org)
    closing = balances(book, as_of=end, organisation=org)

    def total(found: dict[int, Decimal], keep: Any) -> Decimal:
        return sum(
            (found.get(pk, ZERO) for pk, kind, subtype, role in rows if keep(kind, subtype, role)),
            ZERO,
        )

    revenue = -total(period, lambda kind, _s, _r: kind == AccountType.REVENUE)
    expenses = total(period, lambda kind, _s, _r: kind == AccountType.EXPENSE)
    cash = total(closing, lambda _k, subtype, _r: subtype == AccountSubtype.BANK)
    receivable = total(closing, lambda _k, _s, role: role == SystemRole.AR)
    payable = -total(closing, lambda _k, _s, role: role == SystemRole.AP)
    current_assets = total(closing, lambda _k, subtype, _r: subtype in CURRENT_ASSETS)
    current_liabilities = -total(closing, lambda _k, subtype, _r: subtype in CURRENT_LIABILITIES)
    ratio = (
        (current_assets / current_liabilities).quantize(Decimal("0.01"))
        if current_liabilities
        else None
    )

    def metric(key: str, label: str, value: Decimal | None, fmt: str = "money") -> dict[str, Any]:
        return {
            "key": key,
            "label": label,
            "value": None if value is None else f"{value:.2f}",
            "format": fmt,
        }

    metrics = [
        metric("revenue", _("Revenue"), revenue),
        metric("expenses", _("Expenses"), expenses),
        metric("net_income", _("Net income"), revenue - expenses),
        metric("cash", _("Cash and bank"), cash),
        metric("receivables", _("Accounts receivable"), receivable),
        metric("payables", _("Accounts payable"), payable),
        metric("current_ratio", _("Current ratio"), ratio, "ratio"),
    ]
    return SectionContent("metrics", str(_("Key figures")), {"metrics": metrics})


def render_commentary(context: SectionContext) -> SectionContent:
    text = str(context.options.get("text") or "")
    paragraphs = [" ".join(block.split()) for block in text.replace("\r", "").split("\n\n")]
    return SectionContent(
        "text",
        str(context.options.get("heading") or _("Commentary")),
        {"paragraphs": [p for p in paragraphs if p]},
    )


register_section(
    SectionType(
        key="report",
        label=gettext_lazy("Report"),
        description=gettext_lazy("One of the reports, for the pack's period and book."),
        render=render_report,
        options=(
            OptionSpec("report", "choice", choices=PACK_REPORTS, required=True),
            OptionSpec("budget", "text", max_length=200),
        ),
        group="reports",
    )
)
register_section(
    SectionType(
        key="kpis",
        label=gettext_lazy("Key figures"),
        description=gettext_lazy(
            "Revenue, expenses, net income, cash, receivables, payables and the current ratio."
        ),
        render=render_kpis,
    )
)
register_section(
    SectionType(
        key="commentary",
        label=gettext_lazy("Commentary"),
        description=gettext_lazy("Your own text: results, outlook, recommendations."),
        render=render_commentary,
        options=(
            OptionSpec("heading", "text", max_length=200),
            OptionSpec("text", "longtext"),
        ),
    )
)


# ---- the engagement report (K-06-T05) -----------------------------------------------------------


class SectionUnavailable(Exception):
    """A section can't be rendered (``code`` names why); the run fails with the reason."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


def render_engagement(context: SectionContext) -> SectionContent:
    from .placeholders import render, values_for
    from .templates import resolve

    kind = context.options["type"]
    template = resolve(context.organisation, kind, context.language) or resolve(
        context.organisation, kind, "en-ca"
    )
    if template is None:
        raise SectionUnavailable(
            _("There's no published engagement template of this type."),
            code="packs.section.no_template",
        )
    values = values_for(context.organisation, context.params, context.options, context.language)
    rendered = render(template.body, values)
    return SectionContent(
        "letter",
        template.name,
        {
            **rendered.as_dict(),
            "template": {
                "id": str(template.public_id),
                "type": template.type,
                "scope": template.scope,
                "version": template.version,
                "label": template.label,
                "review_status": template.review_status,
            },
        },
    )


register_section(
    SectionType(
        key="engagement_report",
        label=gettext_lazy("Engagement report"),
        description=gettext_lazy(
            "Notice to reader (legacy), compilation or review engagement report, from the "
            "practice's published template (else Numo9's wording)."
        ),
        render=render_engagement,
        options=(
            OptionSpec("type", "choice", choices=("compilation", "review", "ntr"), required=True),
            OptionSpec("signing_accountant", "text", max_length=200),
            OptionSpec("report_date", "date"),
            OptionSpec("framework", "text", max_length=200),
        ),
    )
)
