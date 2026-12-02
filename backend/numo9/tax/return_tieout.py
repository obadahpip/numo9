"""Return tie-out to the tax control accounts (G-04-T04): does a period's return agree with the
ledger? One check for every filing registration — the QST return against **QST payable** and
**QST ITR** (C-01 control accounts), the GST/HST return against GST/HST payable and the ITC
receivable.

``tie_out(period)`` → ``{"basis", "rows", "difference", "ties"}``; each row is
``{"key", "label", "line", "account", "gl", "worksheet", "difference", "journals"}``:

- **payable** (``control:<role>``) — the payable account's movement in the period (credits −
  debits, accounting book) against the tax collected line (203 / 103);
- **receivable** — the ITR / ITC account's movement (debits − credits) against the recoverable
  line (206 / 106);
- **late adjustments** (``late``) — the net tax the late adjustments carried *into* the period
  posted to the two accounts (their journals are dated in a filed period) against lines
  204 − 207 (104 − 107) from the books.

A journal dated in the period whose tax is carried out to a later period (a late adjustment of
this filed period) is left out of the period's GL movement: its tax is on the later return.
``journals`` lists the journals that posted to the control account in the period **without tax
lines** (a manual journal straight to QST payable) — the usual cause of a difference, as in the
tax-to-GL tie-out report (G-05-T08). The worksheet side is always the accrual figure of the
line calculators (the ledger is on accrual): under the cash basis ``basis`` says so and the
return's own lines may differ by the unpaid documents. Amounts are ``"0.00"`` text; ``ties``
when every difference is 0.00.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

ZERO = Decimal("0.00")

#: The return lines each side of the tie-out compares with, per registration type.
TIE_LINES = {
    "rt": {"collected": "103", "recoverable": "106", "added": "104", "deducted": "107"},
    "qst": {"collected": "203", "recoverable": "206", "added": "204", "deducted": "207"},
}


def _movement(lines: Any, sign: int) -> Decimal:
    from django.db.models import Sum
    from django.db.models.functions import Coalesce

    moved = lines.aggregate(d=Coalesce(Sum("debit"), ZERO), c=Coalesce(Sum("credit"), ZERO))
    return Decimal((moved["d"] - moved["c"]) * sign)


def _untaxed(organisation: Any, account: Any, period: Any, skip: set[int]) -> list[dict[str, str]]:
    from numo9.ledger.models import LOCKED_STATUSES, JournalLine
    from numo9.ledger.sequence import format_journal_number

    from .models import TaxLine

    rows = (
        JournalLine.objects.filter(
            account=account,
            entry__status__in=LOCKED_STATUSES,
            entry__date__gte=period.start,
            entry__date__lte=period.end,
        )
        .exclude(entry__in=TaxLine.objects.values("entry"))
        .exclude(entry_id__in=skip)
        .select_related("entry")
        .order_by("entry__date", "entry_id", "line_no")
    )
    return [
        {
            "journal": format_journal_number(organisation, line.entry.number),
            "entry": str(line.entry.public_id),
            "date": line.entry.date.isoformat(),
            "narration": line.entry.narration,
            "amount": f"{line.credit - line.debit:.2f}"
            if account.system_role.endswith("payable")
            else f"{line.debit - line.credit:.2f}",
            "url": f"/o/{organisation.public_id}/accounting/journals/{line.entry.public_id}",
        }
        for line in rows
    ]


def tie_out(period: Any) -> dict[str, Any]:
    """The period's return against its control accounts (module docstring)."""
    from django.utils.translation import gettext as _

    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import Account
    from numo9.tenancy.context import org_context

    from .models import LateAdjustment
    from .return_lines import (
        RETURN_KINDS,
        ReturnBooks,
        adjustments_added,
        adjustments_deducted,
        collected,
        recoverable,
    )
    from .returns import REGISTRATION_ROLES
    from .settings import report_basis

    organisation = period.organisation
    kind = period.registration.type
    payable_role, receivable_role = REGISTRATION_ROLES[kind]
    lines = TIE_LINES[kind]
    with org_context(organisation):
        books = ReturnBooks(period, RETURN_KINDS[kind], "accrual")
        accounts = {
            a.system_role: a
            for a in Account.objects.filter(system_role__in=(payable_role, receivable_role))
        }
        carried_out = set(
            LateAdjustment.objects.filter(filed_period=period).values_list("journal_id", flat=True)
        )
        carried_in = set(
            LateAdjustment.objects.filter(target_period=period).values_list("journal_id", flat=True)
        )
        rows: list[dict[str, Any]] = []
        sides = (
            (payable_role, -1, "collected", collected(books)),
            (receivable_role, 1, "recoverable", recoverable(books)),
        )
        late_gl = ZERO
        for role, sign, side, worksheet in sides:
            account = accounts.get(role)
            if account is None:
                continue
            gl = _movement(
                posted_lines(
                    "accounting", date_from=period.start, date_to=period.end, accounts=[account.pk]
                ).exclude(entry_id__in=carried_out),
                sign,
            )
            # net tax of the late adjustments carried in: payable credits − ITR debits
            late = _movement(
                posted_lines("accounting", accounts=[account.pk]).filter(entry_id__in=carried_in),
                sign,
            )
            late_gl += late if side == "collected" else -late
            rows.append(
                {
                    "key": f"control:{role}",
                    "label": str(account),
                    "line": lines[side],
                    "account": account.code,
                    "gl": gl,
                    "worksheet": worksheet,
                    "journals": _untaxed(organisation, account, period, carried_out),
                }
            )
        rows.append(
            {
                "key": "late",
                "label": str(_("Late adjustments carried into the period")),
                "line": f"{lines['added']} − {lines['deducted']}",
                "account": "",
                "gl": late_gl,
                "worksheet": adjustments_added(books) - adjustments_deducted(books),
                "journals": [],
            }
        )
        basis = report_basis(organisation)[0]
    difference = ZERO
    for row in rows:
        off = row["gl"] - row["worksheet"]
        difference += off
        row["difference"] = f"{off:.2f}"
        row["gl"] = f"{row['gl']:.2f}"
        row["worksheet"] = f"{row['worksheet']:.2f}"
    return {
        "basis": basis,
        "rows": rows,
        "difference": f"{difference:.2f}",
        "ties": all(r["difference"] == "0.00" for r in rows),
    }
