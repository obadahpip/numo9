"""Statement lines sent through the public API (W-02-T26): the ``BankStatementSource`` of Numo9's
own banking app (Numo9 Bank, source ``numo9_bank``) and of any integration holding the
``bank_statements:write`` scope (source ``api``).

``ApiStatementSource(lines)`` (``Numo9BankStatementSource`` for Numo9 Bank) turns the request's
lines into normalised ``RawLine`` objects — nothing else changes: ``import_lines(bank, source,
user)`` creates the import batch and commits it through F-02's ``commit_import``, so the
duplicate rule (fingerprints, F-02-T07), the locking, the counts, the statement balance and the
audit entry are exactly a file import's. Sending the same lines again imports **0** new ones
(they are duplicates).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, ClassVar

from ..models import BankAccount, StatementImport
from .layout import RawLine
from .source import Balance, BankStatementSource, StatementBalances

SOURCE_API = "api"
SOURCE_NUMO9_BANK = "numo9_bank"
MAX_LINES = 2000


@dataclass(frozen=True)
class SentLine:
    date: dt.date
    amount: Decimal
    description: str = ""
    payee: str = ""
    reference: str = ""
    fitid: str = ""
    balance: Decimal | None = None


class ApiStatementSource(BankStatementSource):
    """Lines of an integration (``bank_statements:write``)."""

    source_name: ClassVar[str] = SOURCE_API

    def __init__(self, lines: list[SentLine]) -> None:
        self.lines = lines

    def fetch_lines(self) -> list[RawLine]:
        return [
            RawLine(
                row=n,
                date=line.date,
                amount=line.amount,
                description=line.description,
                payee=line.payee,
                reference=line.reference,
                fitid=line.fitid,
                balance=line.balance,
            )
            for n, line in enumerate(self.lines, start=1)
        ]

    def balances(self) -> StatementBalances:
        known = [line for line in self.lines if line.balance is not None]
        if not known:
            return StatementBalances()
        last = max(known, key=lambda line: line.date)
        assert last.balance is not None  # noqa: S101 - filtered above
        return StatementBalances(closing=Balance(last.balance, last.date))


class Numo9BankStatementSource(ApiStatementSource):
    """Lines of Numo9's own banking app (W-02 Numo9 Bank)."""

    source_name: ClassVar[str] = SOURCE_NUMO9_BANK


def import_lines(
    bank: BankAccount, source: ApiStatementSource, *, user: Any = None
) -> StatementImport:
    """Create the batch and commit it (F-02's rules); returns the committed batch."""
    from .service import commit_import

    batch = StatementImport(
        organisation_id=bank.organisation_id,
        bank_account=bank,
        file_name=f"{source.source_name} {dt.date.today().isoformat()}",
        source_name=source.source_name,
        file_format="api",
        lines_total=len(source.lines),
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    batch.save()
    return commit_import(batch, source, user=user)
