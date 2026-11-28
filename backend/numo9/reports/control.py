"""Control vs sub-ledger reconciliation (K-03-T05, gap-54): does the AR / AP control account
agree with the open documents, and if not, which journals make the difference?

``reconcile_control(organisation, side, as_at)`` → ``ControlReconciliation``:

- **control balance** — the balance of the side's control accounts (the flagged system accounts,
  C-01: ``SystemRole.AR`` / ``SystemRole.AP``) at the end of ``as_at``: posted (and reversed)
  journal lines of the accounting book dated on or before it — debits − credits for receivables,
  credits − debits for payables, so both read "positive = owed";
- **sub-ledger total** — Σ the open items of the side as at (K-03-T01; the aging total);
- **difference** = control − sub-ledger, and the **offending journals** that explain it: every
  journal with lines on a control account **without a contact** (a manual journal to AR, a bank
  transaction coded straight to AP…) — no document and no contact, so no sub-ledger can hold it —
  with its net amount on the control accounts (same sign as the difference). ``unexplained`` is
  what the list doesn't account for (zero when every difference comes from such journals).

A journal line **with a contact** on a control account counts in the sub-ledger (C-03
contact-on-line): ``ControlJournalItems``, registered as an open-item source for both sides, turns
the control-account lines of journals that no document source covers (anything but the sales /
purchases documents, payments, credits and the conversion's opening balances) into open items —
one per journal and contact, dated (and due) on the journal's date, kind ``journal``.

``ar_control_reconciliation`` / ``ap_control_reconciliation`` are the report definitions: rows
``control``, ``subledger``, the ``journal:<public id>`` rows under ``offending``, ``unexplained``;
total ``difference``; an ``error`` alert (``reports.control.difference``) when the two differ.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, ClassVar

from django.db.models import Q, Sum
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from .engine import Column, ParamSpec, ReportDefinition, ReportRow, register
from .open_items import ZERO, OpenDocument, Side, open_items, register_source

CENT = Decimal("0.01")
#: The journals' sources a side's document sources already hold (their lines are documents).
COVERED: dict[str, tuple[str, ...]] = {
    "receivables": ("sales.", "conversion."),
    "payables": ("purchases.", "conversion."),
}


def control_role(side: Side) -> str:
    from numo9.ledger.models import SystemRole

    return str(SystemRole.AR if side == "receivables" else SystemRole.AP)


def _sign(side: Side) -> int:
    return 1 if side == "receivables" else -1


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def _control_lines(organisation: Any, side: Side, as_at: dt.date) -> Any:
    from numo9.ledger.models import LOCKED_STATUSES, Book, JournalLine

    return JournalLine._base_manager.filter(
        organisation=organisation,
        account__system_role=control_role(side),
        entry__status__in=sorted(LOCKED_STATUSES),
        book__in=(Book.BOTH, Book.ACCOUNTING),
        date__lte=as_at,
    )


def _covered(side: Side) -> Q:
    query = Q()
    for prefix in COVERED[side]:
        query |= Q(entry__source_type__startswith=prefix)
    return query


@dataclass(frozen=True)
class OffendingJournal:
    """A journal on a control account without a contact (module docstring)."""

    public_id: str
    number: str  # "JE-000042"
    date: dt.date
    narration: str
    amount: Decimal  # its net on the control accounts, signed like the difference
    url: str  # the journal (or its source document)
    reason: str = "no_contact"


@dataclass
class ControlReconciliation:
    side: Side
    as_at: dt.date
    control_balance: Decimal
    subledger_total: Decimal
    accounts: list[str] = field(default_factory=list)  # "1200 · Accounts receivable"
    offending: list[OffendingJournal] = field(default_factory=list)

    @property
    def difference(self) -> Decimal:
        return self.control_balance - self.subledger_total

    @property
    def explained(self) -> Decimal:
        return sum((j.amount for j in self.offending), ZERO)

    @property
    def unexplained(self) -> Decimal:
        return self.difference - self.explained

    @property
    def reconciled(self) -> bool:
        return self.difference == ZERO


def reconcile_control(organisation: Any, side: Side, as_at: dt.date) -> ControlReconciliation:
    """GL control balance vs the open items, with the journals that explain a difference."""
    from numo9.ledger.models import Account, JournalEntry
    from numo9.ledger.sequence import format_journal_number

    from .drill import source_link

    sign = _sign(side)
    lines = _control_lines(organisation, side, as_at)
    totals = lines.aggregate(debit=Sum("debit"), credit=Sum("credit"))
    control = sign * (_money(totals["debit"]) - _money(totals["credit"]))
    subledger = sum((i.outstanding for i in open_items(organisation, side, as_at)), ZERO)
    accounts = [
        f"{account.code} · {account.name}"
        for account in Account._base_manager.filter(
            organisation=organisation, system_role=control_role(side)
        ).order_by("code")
    ]
    loose = (
        lines.filter(contact__isnull=True)
        .order_by()
        .values("entry_id")
        .annotate(debit=Sum("debit"), credit=Sum("credit"))
    )
    nets = {row["entry_id"]: sign * (_money(row["debit"]) - _money(row["credit"])) for row in loose}
    offending: list[OffendingJournal] = []
    entries = JournalEntry._base_manager.filter(pk__in=[pk for pk, net in nets.items() if net])
    for entry in entries.order_by("date", "number", "pk"):
        link = source_link(organisation, entry)
        offending.append(
            OffendingJournal(
                public_id=str(entry.public_id),
                number=format_journal_number(organisation, entry.number),
                date=entry.date,
                narration=entry.narration,
                amount=nets[entry.pk],
                url=link["journal_url"],
            )
        )
    return ControlReconciliation(side, as_at, control, subledger, accounts, offending)


# ---- journals with a contact count in the sub-ledger (C-03 contact-on-line) --------------------


class ControlJournalItems:
    """Control-account lines with a contact from journals no document source covers."""

    def __init__(self, side: Side) -> None:
        self.side: Side = side

    def open_documents(
        self, organisation: Any, as_at: dt.date, contacts: set[int] | None
    ) -> list[OpenDocument]:
        from numo9.ledger.models import JournalEntry
        from numo9.ledger.sequence import format_journal_number

        lines = (
            _control_lines(organisation, self.side, as_at)
            .filter(contact__isnull=False)
            .exclude(_covered(self.side))
        )
        if contacts is not None:
            lines = lines.filter(contact_id__in=contacts)
        sign = _sign(self.side)
        nets: dict[tuple[int, int], Decimal] = defaultdict(lambda: ZERO)
        for row in (
            lines.order_by()
            .values("entry_id", "contact_id")
            .annotate(debit=Sum("debit"), credit=Sum("credit"))
        ):
            nets[(row["entry_id"], row["contact_id"])] += sign * (
                _money(row["debit"]) - _money(row["credit"])
            )
        wanted = {entry for (entry, _contact), net in nets.items() if net}
        entries = {e.pk: e for e in JournalEntry._base_manager.filter(pk__in=wanted)}
        out: list[OpenDocument] = []
        for (entry_id, contact_id), net in nets.items():
            entry = entries.get(entry_id)
            if entry is None:
                continue
            out.append(
                OpenDocument(
                    side=self.side,
                    kind="journal",
                    contact_id=contact_id,
                    document=format_journal_number(organisation, entry.number) or str(_("Journal")),
                    ref=str(entry.public_id),
                    date=entry.date,
                    due_date=entry.date,
                    original=net,
                    outstanding=net,
                )
            )
        return out


AR_JOURNALS = register_source(ControlJournalItems("receivables"))
AP_JOURNALS = register_source(ControlJournalItems("payables"))


# ---- report definitions --------------------------------------------------------------------


class _ControlReport(ReportDefinition):
    side: ClassVar[Side] = "receivables"
    params = (ParamSpec("as_of", "date"),)

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column("amount", str(_("Amount")))]

    def query(self, organisation: Any, params: dict[str, Any]) -> ControlReconciliation:
        from numo9.contacts.models import organisation_today

        as_at = params.get("as_of") or organisation_today(organisation)
        params["as_of"] = as_at
        return reconcile_control(organisation, self.side, as_at)

    def rows(self, data: ControlReconciliation, params: dict[str, Any]) -> list[ReportRow]:
        from numo9.documents.formatting import format_date

        control = (
            _("Accounts receivable control balance")
            if self.side == "receivables"
            else _("Accounts payable control balance")
        )
        out = [
            ReportRow("control", control, values=[data.control_balance]),
            ReportRow("subledger", _("Open items (sub-ledger)"), values=[data.subledger_total]),
        ]
        if data.offending:
            out.append(
                ReportRow(
                    "offending",
                    _("Journals on the control account without a contact"),
                    "section",
                )
            )
            for journal in data.offending:
                parts = [journal.number, format_date(journal.date)]
                if journal.narration:
                    parts.append(journal.narration)
                out.append(
                    ReportRow(
                        f"journal:{journal.public_id}",
                        " · ".join(p for p in parts if p),
                        values=[journal.amount],
                        level=1,
                    )
                )
        if data.unexplained != ZERO:
            out.append(ReportRow("unexplained", _("Not explained"), values=[data.unexplained]))
        return out

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        found = {r.key: (r.values[0] or ZERO) for r in rows if r.values}
        difference = found.get("control", ZERO) - found.get("subledger", ZERO)
        return [ReportRow("difference", str(_("Difference")), "total", [difference])]

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        [total] = result.totals
        difference = total.values[0] or ZERO
        if difference == ZERO:
            return []
        from numo9.documents.formatting import format_money

        journals = [r for r in result.rows if r.key.startswith("journal:")]
        return [
            {
                "code": "reports.control.difference",
                "level": "error",
                "message": _(
                    "The control account differs from the open items by %(amount)s. "
                    "Journals without a contact found: %(count)s."
                )
                % {"amount": format_money(difference), "count": len(journals)},
            }
        ]


@register
class ArControlReconciliation(_ControlReport):
    id = "ar_control_reconciliation"
    slug = "ar-control-reconciliation"
    name = _lazy("Accounts receivable reconciliation")
    description = _lazy(
        "The accounts receivable control account against the open invoices, credits and "
        "prepayments on a date; any difference names the journals posted without a customer."
    )
    category = "sales"
    side = "receivables"
    keywords = (_lazy("AR control"), _lazy("sub-ledger"), "rapprochement des comptes clients")


@register
class ApControlReconciliation(_ControlReport):
    id = "ap_control_reconciliation"
    slug = "ap-control-reconciliation"
    name = _lazy("Accounts payable reconciliation")
    description = _lazy(
        "The accounts payable control account against the open bills and supplier credits on a "
        "date; any difference names the journals posted without a supplier."
    )
    category = "purchases"
    side = "payables"
    keywords = (_lazy("AP control"), _lazy("sub-ledger"), "rapprochement des comptes fournisseurs")
