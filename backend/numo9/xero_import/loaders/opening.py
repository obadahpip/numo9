"""Loader — opening balances at the conversion date, through the C-05 conversion service
(T-01-T33).

The **trial balance as at the day before the conversion date** (``ImportFile.as_at``, read from
the report's "As at …" title) becomes the lines of the organisation's C-05 conversion session
(``start_conversion`` when it has none; refused when it has one at another date or already
finalised): each Xero account's balance on the Numo9 account it became (``common.account``),
several Xero accounts on one Numo9 account added together, Xero's single 820 Sales Tax shared
among the five tax control accounts as the accepted 820 split says (T-01-T17). The receivable
and payable control lines are the trial balance's: the **open documents** behind them come from
the aged receivables / payables (T-01-T34 / T35), and C-05's difference checks that they tie
(``conversion.control_mismatch`` names both figures).

**Never a balancing line** — the loader writes exactly the trial balance. An unbalanced one stays
unbalanced: C-05 shows the difference and refuses to finalise (``conversion.unbalanced``, gap
#47); Xero's 840 Historical Adjustment is imported as what it is (the conversion suspense
account, visible and flagged by K-09), never created by Numo9.

Each line is linked to its account's Xero code (``ExternalRef`` ``opening_balance``): a re-import
replaces a changed balance (update), leaves an equal one alone (skip) and removes the line of an
account no longer in the trial balance. Trial balances dated after the conversion date are the
tie-out's (T-01-T45), not openings.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.conversion.models import ConversionLine, ConversionSession
from numo9.conversion.services import current_session, remove_line, set_line, start_conversion
from numo9.ledger.models import Account, SystemRole
from numo9.ledger.renumber import acting_as

from ..dryrun import LoaderReport
from ..models import DecisionKind, ExportType, ImportBatch, ImportFile
from . import common
from .common import ZERO, LoadError, SourceRow

NAME = "opening_balances"
EXPORT_TYPES = (ExportType.TRIAL_BALANCE,)
ORDER = 40
EXTERNAL_TYPE = "opening_balance"
SALES_TAX = "820"


def opening_file(batch: ImportBatch) -> ImportFile | None:
    """The trial balance as at the day before the conversion date (the latest one dated on or
    before it, when the exact day isn't there)."""
    day = batch.conversion_date - dt.timedelta(days=1)
    candidates = [
        f for f in common.files(batch, ExportType.TRIAL_BALANCE) if f.as_at and f.as_at <= day
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda f: f.as_at or day)


def tb_rows(batch: ImportBatch, file: ImportFile) -> list[SourceRow]:
    return [r for r in common.rows(batch, ExportType.TRIAL_BALANCE) if r.file_id == file.pk]


def xero_code(row: SourceRow) -> str:
    code = row.text("account_code")
    if code:
        return code
    name = row.text("account")  # "Sales (4000)" when the report has no code column
    if name.endswith(")") and "(" in name:
        return name.rsplit("(", 1)[1].rstrip(")").strip()
    return name


def session_for(batch: ImportBatch, person: Any) -> ConversionSession:
    session = current_session(batch.organisation)
    if session is None:
        return start_conversion(batch.organisation, batch.conversion_date, user=person)
    if session.is_finalised:
        raise LoadError(
            _("The opening balances are already finalised: a conversion import can't change them.")
        )
    if session.conversion_date != batch.conversion_date:
        raise LoadError(
            _(
                "The organisation's opening balances are at %(date)s, not at the import's "
                "conversion date: change one of them so they agree."
            )
            % {"date": session.conversion_date.isoformat()}
        )
    return session


def split_parts(batch: ImportBatch, balance: Decimal) -> list[tuple[str, Decimal]]:
    """820's balance (debit positive) shared by the accepted split (liability-sign parts)."""
    split = common.answer(batch, DecisionKind.ACCOUNT, "820:split") or {}
    parts = [(str(p["role"]), Decimal(str(p["amount"]))) for p in split.get("parts") or []]
    decided = -sum((a for _r, a in parts), ZERO)  # back to debit positive
    if not parts or decided != balance:
        return [(SystemRole.GST_HST_PAYABLE, balance)]  # the split was for another balance
    return [(role, -amount) for role, amount in parts if amount]


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    person = common.person(batch, context)
    file = opening_file(batch)
    if file is None:
        if common.files(batch, ExportType.TRIAL_BALANCE):
            report.reject(
                "",
                None,
                _(
                    "There's no trial balance as at %(date)s, the day before the conversion "
                    "date: export it from Xero and add it to bring in the opening balances."
                )
                % {"date": (batch.conversion_date - dt.timedelta(days=1)).isoformat()},
            )
        return report
    try:
        with acting_as(person), common.attributed(batch, None, file=file.name):
            session = session_for(batch, person)
    except LoadError as error:
        report.reject(file.name, None, str(error))
        return report
    cache: dict[str, Any] = {}
    sums: dict[int, Decimal] = defaultdict(lambda: ZERO)
    accounts: dict[int, Account] = {}
    sources: dict[int, list[SourceRow]] = defaultdict(list)
    for row in tb_rows(batch, file):
        code = xero_code(row)
        balance = row.amount("debit") - row.amount("credit")
        if code == SALES_TAX:
            targets: list[tuple[Account, Decimal]] = []
            for role, amount in split_parts(batch, balance):
                found = Account.objects.filter(system_role=role).first()
                if found is None:
                    report.reject(
                        row.file,
                        row.row,
                        _("No %(role)s account for the 820 split.")
                        % {"role": SystemRole(role).label},
                    )
                    targets = []
                    break
                targets.append((found, amount))
        else:
            found = common.account(batch, code, cache)
            if found is None:
                report.reject(
                    row.file,
                    row.row,
                    _("Account %(code)s isn't in the imported chart of accounts.") % {"code": code},
                )
                continue
            targets = [(found, balance)]
        for target, amount in targets:
            sums[target.pk] += amount
            accounts[target.pk] = target
            sources[target.pk].append(row)
    kept: set[str] = set()
    for pk, amount in sorted(sums.items(), key=lambda item: accounts[item[0]].code):
        target = accounts[pk]
        first = sources[pk][0]
        kept.add(target.code.lower())

        def write(
            target: Account = target, amount: Decimal = amount, first: SourceRow = first
        ) -> str:
            debit, credit = (amount, ZERO) if amount >= 0 else (ZERO, -amount)
            existing = ConversionLine.objects.filter(
                session=session, account=target, deleted_at__isnull=True
            ).first()
            if existing is not None and (existing.debit, existing.credit) == (debit, credit):
                common.link(batch, existing, EXTERNAL_TYPE, target.code)
                return "skip"
            with acting_as(person):
                line = set_line(
                    session,
                    target,
                    debit=debit,
                    credit=credit,
                    description=_("Xero trial balance at %(date)s")
                    % {"date": (file.as_at or batch.conversion_date).isoformat()},
                )
            common.link(batch, line, EXTERNAL_TYPE, target.code)
            for row in sources[target.pk]:
                common.written(batch, row, line)
            return "create" if existing is None else "update"

        common.each(batch, report, first, write)
    # Lines this import made earlier for accounts no longer in the trial balance.
    from ..models import ExternalRef

    for ref in ExternalRef.objects.filter(external_type=EXTERNAL_TYPE):
        if ref.external_id in kept:
            continue
        line = ConversionLine.objects.filter(
            public_id=ref.target_id, deleted_at__isnull=True
        ).first()
        if line is not None and line.session_id == session.pk:
            with acting_as(person), common.attributed(batch, None, file=file.name):
                remove_line(session, line.account)
            report.add("update")
        ref.delete()
    debit = sum((max(v, ZERO) for v in sums.values()), ZERO)
    credit = sum((max(-v, ZERO) for v in sums.values()), ZERO)
    report.totals = {
        "debit": format(debit, "f"),
        "credit": format(credit, "f"),
        "difference": format(debit - credit, "f"),
        "as_at": (file.as_at or batch.conversion_date).isoformat(),
    }
    return report
