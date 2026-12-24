"""The finance reports in the K-01 report engine (FN-05-T11): runner definitions over the FN-05
services, so the shared runner (book switch, drill-down, layouts, notes) and the K-01 exports
(PDF / XLSX / CSV with the organisation's display and legal name header) serve them.

=====================  =========================  ===========================================
id                     slug                       service
=====================  =========================  ===========================================
``loan_continuity``    ``loan-continuity``        ``continuity.continuity`` (FN-05-T03)
``interest_by_loan``   ``interest-by-loan``       ``interest.interest_report`` (FN-05-T04)
``loan_schedule_summary``  ``loan-schedule-summary``  ``schedule_summary`` (FN-05-T05)
``credit_terms_report``    ``credit-terms-report``    ``credit_terms.credit_terms_report`` (T06)
``shareholder_loans``  ``shareholder-loans``      ``shareholder.shareholder_report`` (T07)
=====================  =========================  ===========================================

Category ``finance``; feature key ``finance.reports.read`` (402 without the Finance product); the
period reports take ``date_from`` / ``date_to`` (required; the runner's presets fill them) and
``book`` = ``accounting`` / ``tax`` / ``side_by_side`` (Accounting · Adjustments · Tax per value
column, K-07-T14). The schedule summary takes ``as_of`` and no book (a schedule is the same in both
books). Every loan figure drills to the journal lines behind it (per column: the loan account, or
its interest account for the interest columns) and carries the loan's id (``drill.loan``) for the
schedule drill. A GL difference is a ``warning`` alert; the services' warnings are ``info`` alerts.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.reports.engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportError,
    ReportRow,
    register,
)

ZERO = Decimal("0.00")
FEATURE = "finance.reports.read"
BOOKS = ("accounting", "tax", "side_by_side")
CATEGORY = "finance"


def _period(params: dict[str, Any]) -> tuple[dt.date, dt.date]:
    start, end = params["date_from"], params["date_to"]
    if end < start:
        raise ReportError("date_to is before date_from.", code="reports.param.invalid")
    return start, end


def _period_params(*extra: ParamSpec) -> tuple[ParamSpec, ...]:
    return (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("book", "choice", "accounting", BOOKS),
        *extra,
    )


def _sum_rows(rows: Sequence[ReportRow], width: int) -> list[Decimal | None]:
    return [sum((r.values[i] or ZERO for r in rows), ZERO) for i in range(width)]


class _FinanceReport(ReportDefinition):
    category = CATEGORY
    feature = FEATURE
    side_by_side = True


# ---- loan continuity -----------------------------------------------------------------------------

CONTINUITY_COLUMNS = (
    ("opening", gettext_lazy("Opening")),
    ("additions", gettext_lazy("Additions")),
    ("repaid", gettext_lazy("Principal repaid")),
    ("interest_charged", gettext_lazy("Interest charged")),
    ("interest_paid", gettext_lazy("Interest paid")),
    ("closing", gettext_lazy("Closing")),
    ("current", gettext_lazy("Current portion")),
    ("long_term", gettext_lazy("Long-term portion")),
)
DIRECTIONS = (("borrowed", gettext_lazy("Borrowed")), ("lent", gettext_lazy("Lent")))


def _loan_drill(roll: Any, start: dt.date, end: dt.date, book: str) -> dict[str, Any]:
    loan = roll.loan
    account = loan.loan_account.code
    interest = loan.interest_account.code if loan.interest_account_id else account
    before = start - dt.timedelta(days=1)
    per = [
        {"account": account, "to": before},
        {"account": account, "from": start, "to": end},
        {"account": account, "from": start, "to": end},
        {"account": interest, "from": start, "to": end},
        {"account": interest, "from": start, "to": end},
        {"account": account, "to": end},
        {"account": account, "to": end},
        {"account": account, "to": end},
    ]
    return {"account": account, "book": book, "loan": str(loan.public_id), "columns": per}


@register
class LoanContinuityReport(_FinanceReport):
    id = "loan_continuity"
    slug = "loan-continuity"
    name = gettext_lazy("Loan continuity")
    description = gettext_lazy(
        "Every loan rolled forward: opening, additions, principal repaid, interest, closing and "
        "the current / long-term split, tied to the GL."
    )
    keywords = (gettext_lazy("loan roll-forward"), gettext_lazy("debt continuity"),
                gettext_lazy("current portion of long-term debt"))  # fmt: skip
    params = _period_params()

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column(key, str(label)) for key, label in CONTINUITY_COLUMNS]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from .continuity import continuity

        start, end = _period(params)
        return continuity(organisation, start, end, params["book"])

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        width = len(CONTINUITY_COLUMNS)
        rows: list[ReportRow] = []
        for direction, label in DIRECTIONS:
            rolls = data.borrowed if direction == "borrowed" else data.lent
            if not rolls:
                continue
            rows.append(ReportRow(f"section:{direction}", str(label), "section"))
            members = [
                ReportRow(
                    f"loan:{roll.loan.public_id}",
                    roll.loan.label,
                    values=[getattr(roll, key) for key, _l in CONTINUITY_COLUMNS],
                    level=1,
                    drill=_loan_drill(roll, data.date_from, data.date_to, data.book),
                )
                for roll in rolls
            ]
            rows += members
            rows.append(
                ReportRow(
                    f"total:{direction}",
                    _("Total %(group)s") % {"group": str(label).lower()},
                    "total",
                    _sum_rows(members, width),
                )
            )
        return rows

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        from .continuity import continuity

        params = result.params
        data = continuity(organisation, params["date_from"], params["date_to"], params["book"])
        found = [{**w, "level": "info"} for w in data.warnings]
        for direction, _label in DIRECTIONS:
            if data.difference(direction):
                found.append(
                    {
                        "code": "finance.continuity.gl_difference",
                        "level": "warning",
                        "message": _(
                            "The closing balance %(closing)s differs from the loan accounts in "
                            "the GL (%(gl)s)."
                        )
                        % {
                            "closing": f"{data.closing(direction):.2f}",
                            "gl": f"{data.gl.get(direction, ZERO):.2f}",
                        },
                    }
                )
        return found


# ---- interest by loan and period -----------------------------------------------------------------

INTEREST_COLUMNS = (
    ("accrued", gettext_lazy("Accrued (P&L)")),
    ("paid", gettext_lazy("Paid")),
    ("outstanding", gettext_lazy("Accrued − paid")),
)


@register
class InterestByLoanReport(_FinanceReport):
    id = "interest_by_loan"
    slug = "interest-by-loan"
    name = gettext_lazy("Interest by loan and period")
    description = gettext_lazy(
        "Interest expense and income by loan (or by month): accrued vs paid, tied to the GL "
        "interest accounts in each book."
    )
    keywords = (gettext_lazy("interest expense"), gettext_lazy("interest accrued"))
    params = _period_params(ParamSpec("by", "choice", "loan", ("loan", "month")))

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column(key, str(label)) for key, label in INTEREST_COLUMNS]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from .interest import interest_report

        start, end = _period(params)
        return interest_report(organisation, start, end, params["book"], params["by"])

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        from .interest import EXPENSE, INCOME

        labels = {EXPENSE: _("Interest expense"), INCOME: _("Interest income")}
        rows: list[ReportRow] = []
        for section in (EXPENSE, INCOME):
            members = data.section(section)
            if not members:
                continue
            rows.append(ReportRow(f"section:{section}", str(labels[section]), "section"))
            for item in members:
                drill = None
                if item.loan is not None and item.loan.interest_account_id:
                    span = {"account": item.loan.interest_account.code,
                            "from": data.date_from, "to": data.date_to}  # fmt: skip
                    drill = {**span, "book": data.book, "loan": str(item.loan.public_id),
                             "columns": [span, span, span]}  # fmt: skip
                rows.append(
                    ReportRow(
                        item.key,
                        item.label,
                        values=[item.accrued, item.paid, item.outstanding],
                        level=1,
                        drill=drill,
                    )
                )
                for month, (accrued, paid) in sorted(item.months.items()):
                    rows.append(
                        ReportRow(
                            f"{item.key}:{month:%Y-%m}",
                            f"{month:%Y-%m}",
                            values=[accrued, paid, accrued - paid],
                            level=2,
                        )
                    )
            rows.append(
                ReportRow(
                    f"total:{section}",
                    _("Total %(group)s") % {"group": str(labels[section]).lower()},
                    "total",
                    [data.accrued(section), data.paid(section),
                     data.accrued(section) - data.paid(section)],
                )
            )  # fmt: skip
        return rows

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        from .interest import EXPENSE, INCOME, interest_report

        params = result.params
        data = interest_report(organisation, params["date_from"], params["date_to"], params["book"])
        return [
            {
                "code": "finance.interest.gl_difference",
                "level": "warning",
                "message": _("Interest differs from the GL interest accounts by %(diff)s.")
                % {"diff": f"{data.difference(name):.2f}"},
            }
            for name in (EXPENSE, INCOME)
            if data.difference(name)
        ]


# ---- loan schedule summary -----------------------------------------------------------------------

SUMMARY_COLUMNS = (
    ("rate", gettext_lazy("Rate (%)")),
    ("balance", gettext_lazy("Balance")),
    ("next_payment", gettext_lazy("Next payment")),
    ("principal", gettext_lazy("Principal — next 12 months")),
    ("interest", gettext_lazy("Interest — next 12 months")),
    ("cash", gettext_lazy("Cash required — next 12 months")),
)


@register
class LoanScheduleSummaryReport(ReportDefinition):
    id = "loan_schedule_summary"
    slug = "loan-schedule-summary"
    name = gettext_lazy("Loan schedule summary")
    description = gettext_lazy(
        "Every loan's balance, rate, next payment and the cash its schedule needs in the next 12 "
        "months, by loan or by month."
    )
    category = CATEGORY
    feature = FEATURE
    book_specific = False
    keywords = (gettext_lazy("cash requirement"), gettext_lazy("debt maturity"))
    params = (
        ParamSpec("as_of", "date"),
        ParamSpec("by", "choice", "loan", ("loan", "month")),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column(
                key,
                str(label),
                "percent" if key == "rate" else "money",
                totals=key not in ("rate", "next_payment"),
            )
            for key, label in SUMMARY_COLUMNS
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from .schedule_summary import schedule_summary

        params["as_of"] = params.get("as_of") or timezone.localdate()
        return schedule_summary(organisation, params["as_of"])

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        rows: list[ReportRow] = []
        for direction, label in DIRECTIONS:
            members = data.of(direction)
            if not members:
                continue
            rows.append(ReportRow(f"section:{direction}", str(label), "section"))
            if params.get("by") == "month":
                for month, (principal, interest) in data.month_totals(direction).items():
                    rows.append(
                        ReportRow(
                            f"month:{direction}:{month:%Y-%m}",
                            f"{month:%Y-%m}",
                            values=[None, None, None, principal, interest, principal + interest],
                            level=1,
                        )
                    )
            else:
                for item in members:
                    title = item.loan.label
                    if item.next_date is not None:
                        title = _("%(loan)s — next payment %(date)s") % {
                            "loan": title, "date": item.next_date.isoformat()}  # fmt: skip
                    if item.loan.currency and item.fx_rate != 1:
                        title = f"{title} ({item.loan.currency})"
                    rows.append(
                        ReportRow(
                            f"loan:{item.loan.public_id}",
                            title,
                            values=[item.rate, item.balance, item.next_payment, item.principal,
                                    item.interest, item.cash],
                            level=1,
                            drill={"loan": str(item.loan.public_id)},
                        )
                    )  # fmt: skip
            rows.append(
                ReportRow(
                    f"total:{direction}",
                    _("Total %(group)s") % {"group": str(label).lower()},
                    "total",
                    [None, data.total(direction, "balance"), None,
                     data.total(direction, "principal"), data.total(direction, "interest"),
                     data.total(direction, "cash")],
                )
            )  # fmt: skip
        return rows

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        from .schedule_summary import schedule_summary

        data = schedule_summary(organisation, result.params["as_of"])
        if not data.unconverted:
            return []
        return [
            {
                "code": "finance.summary.unconverted",
                "level": "info",
                "message": _("%(count)s foreign-currency loan(s) have no rate and aren't in the "
                             "totals.") % {"count": data.unconverted},
            }
        ]  # fmt: skip


# ---- credit-terms report -------------------------------------------------------------------------

TERMS_COLUMNS = (
    ("count", gettext_lazy("Documents")),
    ("amount", gettext_lazy("Amount")),
    ("missed", gettext_lazy("Missed")),
    ("tax_share", gettext_lazy("Tax share")),
    ("gl", gettext_lazy("GL")),
    ("one_book", gettext_lazy("One-book entries")),
    ("difference", gettext_lazy("Difference")),
)


@register
class CreditTermsReport(_FinanceReport):
    id = "credit_terms_report"
    slug = "credit-terms-report"
    name = gettext_lazy("Credit terms")
    description = gettext_lazy(
        "Discounts captured and missed, interest charged and received, tied to the GL discount "
        "and interest accounts."
    )
    keywords = (gettext_lazy("discounts captured"), gettext_lazy("late interest"))
    params = _period_params()

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column(key, str(label)) for key, label in TERMS_COLUMNS]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from .credit_terms import credit_terms_report

        start, end = _period(params)
        return credit_terms_report(organisation, start, end, params["book"])

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        rows = []
        for row in data.rows:
            span = {"from": data.date_from, "to": data.date_to}
            drill = None
            if row.accounts:
                cell = {**span, "account": row.accounts[0]}
                drill = {**cell, "book": data.book, "columns": [cell] * len(TERMS_COLUMNS)}
            rows.append(
                ReportRow(
                    f"terms:{row.key}",
                    row.label,
                    values=[Decimal(row.count), row.amount, row.missed, row.tax_share, row.gl,
                            row.one_book, row.difference],
                    level=0,
                    drill=drill,
                )
            )  # fmt: skip
        return rows

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        found = []
        for row in result.rows:
            difference = row.values[-1]
            if difference:
                found.append(
                    {
                        "code": "finance.credit_terms.gl_difference",
                        "level": "warning",
                        "message": _("%(row)s differs from the GL by %(diff)s.")
                        % {"row": row.label, "diff": f"{difference:.2f}"},
                    }
                )
        return found


# ---- shareholder loans ---------------------------------------------------------------------------

SHAREHOLDER_COLUMNS = CONTINUITY_COLUMNS[:6]


@register
class ShareholderLoansReport(_FinanceReport):
    id = "shareholder_loans"
    slug = "shareholder-loans"
    name = gettext_lazy("Shareholder loans")
    description = gettext_lazy(
        "Amounts due to and from shareholders: balances, every movement and the interest, with "
        "review points for the tax return."
    )
    keywords = (gettext_lazy("due to shareholder"), gettext_lazy("due from shareholder"))
    params = _period_params()

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column(key, str(label)) for key, label in SHAREHOLDER_COLUMNS]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from .shareholder import shareholder_report

        start, end = _period(params)
        return shareholder_report(organisation, start, end, params["book"])

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        rows: list[ReportRow] = []
        for item in data.loans:
            roll = item.roll
            key = f"loan:{roll.loan.public_id}"
            direction = _("due to the shareholder") if roll.borrowed else _(
                "due from the shareholder")  # fmt: skip
            drill = _loan_drill(roll, data.date_from, data.date_to, data.book)
            drill["columns"] = drill["columns"][: len(SHAREHOLDER_COLUMNS)]
            rows.append(
                ReportRow(
                    key,
                    f"{roll.loan.label} ({direction})",
                    values=[getattr(roll, k) for k, _l in SHAREHOLDER_COLUMNS],
                    drill=drill,
                )
            )
            for index, move in enumerate(item.movements):
                label = f"{move.date.isoformat()} · {move.journal or '—'} · {move.narration}"
                rows.append(
                    ReportRow(
                        f"{key}:move:{index}",
                        label[:200],
                        values=[None, move.increase, move.decrease, None, None, move.balance],
                        level=2,
                    )
                )
            for note in item.notes:
                rows.append(ReportRow(f"{key}:note:{note['code']}", note["message"], "text",
                                      level=1))  # fmt: skip
        return rows


__all__ = [
    "CreditTermsReport",
    "InterestByLoanReport",
    "LoanContinuityReport",
    "LoanScheduleSummaryReport",
    "ShareholderLoansReport",
]
