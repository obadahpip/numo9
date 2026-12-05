"""Shareholder loan report (FN-05-T07): balances, movements and interest of the loans tagged
*shareholder loan* (FN-01: ``Loan.is_shareholder_loan``), for the tax review.

``shareholder_report(organisation, date_from, date_to, book="accounting")`` →
``ShareholderReport`` with one ``ShareholderLoan`` per shareholder loan of the continuity (due to a
shareholder: borrowed; due from a shareholder: lent):

- ``roll`` — the loan's continuity row (opening, additions, repaid, interest charged / paid,
  closing in the book; ``continuity.continuity``);
- ``movements`` — every posted line of the loan account in the period and the book, in date order:
  date, journal number, journal type, narration, increase / decrease of the balance and the
  running balance (it ends on the closing);
- ``notes`` — review points worded as questions for the accountant, never as conclusions:
  ``carried_over_year_end`` — an amount due **from** a shareholder was already owed at the start of
  the financial year that contains ``date_to`` (the repayment rules for shareholder debts, ITA
  15(2) / 15(2.6), look at balances still unpaid one year after the end of the year they arose);
  ``no_interest`` — an amount due from a shareholder at 0 % (a deemed interest benefit, ITA 80.4,
  may apply); ``interest_not_paid`` — interest charged in the period but not paid (the deduction of
  unpaid interest to a related person, ITA 78, may be limited).

Nothing here posts; the figures are those of the continuity and the ledger.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .continuity import LoanRoll, continuity

ZERO = Decimal("0.00")


@dataclass
class Movement:
    date: dt.date
    journal: int | None
    journal_type: str
    narration: str
    increase: Decimal
    decrease: Decimal
    balance: Decimal

    def as_dict(self) -> dict[str, Any]:
        return {
            "date": self.date.isoformat(),
            "journal": self.journal,
            "journal_type": self.journal_type,
            "narration": self.narration,
            "increase": f"{self.increase:.2f}",
            "decrease": f"{self.decrease:.2f}",
            "balance": f"{self.balance:.2f}",
        }


@dataclass
class ShareholderLoan:
    roll: LoanRoll
    movements: list[Movement] = field(default_factory=list)
    notes: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            **self.roll.as_dict(),
            "movements": [m.as_dict() for m in self.movements],
            "notes": list(self.notes),
        }


@dataclass
class ShareholderReport:
    date_from: dt.date
    date_to: dt.date
    book: str
    loans: list[ShareholderLoan]

    def as_dict(self) -> dict[str, Any]:
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "book": self.book,
            "loans": [loan.as_dict() for loan in self.loans],
        }


def _movements(organisation: Any, roll: LoanRoll, date_from: dt.date, date_to: dt.date,
               book: str) -> list[Movement]:  # fmt: skip
    from numo9.ledger.balances import posted_lines

    loan = roll.loan
    with org_context(organisation):
        lines = (
            posted_lines(
                book,
                date_from=date_from,
                date_to=date_to,
                accounts=[loan.loan_account_id],
                organisation=organisation,
            )
            .order_by("date", "entry__number", "line_no")
            .values(
                "date",
                "entry__number",
                "entry__journal_type",
                "entry__narration",
                "debit",
                "credit",
            )  # fmt: skip
        )
        balance = roll.opening
        out = []
        for line in lines:
            debit, credit = Decimal(line["debit"]), Decimal(line["credit"])
            up, down = (credit, debit) if loan.is_borrowed else (debit, credit)
            balance += up - down
            out.append(
                Movement(
                    line["date"] or date_from,
                    line["entry__number"],
                    line["entry__journal_type"],
                    line["entry__narration"],
                    up,
                    down,
                    balance,
                )
            )
    return out


def _notes(organisation: Any, roll: LoanRoll, date_to: dt.date, book: str) -> list[dict[str, str]]:
    from numo9.orgsettings.fiscal import fiscal_year
    from numo9.orgsettings.service import get_settings

    loan = roll.loan
    notes: list[dict[str, str]] = []
    if not loan.is_borrowed and roll.closing > 0:
        with org_context(organisation):
            year_start = fiscal_year(get_settings(organisation), date_to)[0]
        carried = continuity(organisation, year_start, date_to, book)
        found = next((r for r in carried.rolls if r.loan.pk == loan.pk), None)
        if found is not None and found.opening > 0:
            notes.append(
                {
                    "code": "carried_over_year_end",
                    "message": _(
                        "%(amount)s was already due from the shareholder at the start of the "
                        "financial year (%(date)s): check when it must be repaid (ITA 15(2))."
                    )
                    % {"amount": f"{found.opening:.2f}", "date": year_start.isoformat()},
                }
            )
        if loan.nominal_annual_rate == 0:
            notes.append(
                {
                    "code": "no_interest",
                    "message": _(
                        "No interest is charged to the shareholder: a deemed interest benefit "
                        "may apply (ITA 80.4)."
                    ),
                }
            )
    unpaid = roll.interest_charged - roll.interest_paid
    if loan.is_borrowed and unpaid > 0:
        notes.append(
            {
                "code": "interest_not_paid",
                "message": _(
                    "%(amount)s of interest owed to the shareholder is not paid yet: check when "
                    "it can be deducted (ITA 78)."
                )
                % {"amount": f"{unpaid:.2f}"},
            }
        )
    return notes


def shareholder_report(
    organisation: Any, date_from: dt.date, date_to: dt.date, book: str = "accounting"
) -> ShareholderReport:
    """Shareholder loans' balances, movements and interest (module docstring)."""
    rolls = [
        roll
        for roll in continuity(organisation, date_from, date_to, book).rolls
        if roll.loan.is_shareholder_loan
    ]
    loans = [
        ShareholderLoan(
            roll,
            _movements(organisation, roll, date_from, date_to, book),
            _notes(organisation, roll, date_to, book),
        )
        for roll in rolls
    ]
    return ShareholderReport(date_from, date_to, book, loans)


__all__ = ["Movement", "ShareholderLoan", "ShareholderReport", "shareholder_report"]
