"""T5 worksheet (N-08-T11): dividends and interest the organisation paid in a tax year.

**Sources**

- **Flagged accounts** (``T5AccountFlag``): the accountant flags the ledger accounts whose debits
  are T5 income paid — e.g. "Dividends paid" (eligible or other than eligible) and "Interest
  expense — shareholder loan" (interest). ``refresh_worksheet`` lists every debit line of a posted
  journal on those accounts dated in the tax year (accounting book; entries reversed since are left
  out) as a ``T5Payment`` (source ``ledger``), once per journal line (re-running adds new lines,
  removes lines whose journal was reversed and never touches what the user set).
- **Manual payments** (source ``manual``) for anything the ledger doesn't show per recipient (a
  dividend declared in one journal for several shareholders is split on the worksheet: the ledger
  line keeps its amount, manual lines can be added for the other holders).

**Recipients** (``T5Recipient``): recipient type (CRA code 1–5), name, SIN or Business Number
(encrypted, masked on screen), address. A ledger payment gets the recipient whose B-01 contact is
the journal line's contact; otherwise the user chooses one on the worksheet.

``worksheet(organisation, tax_year)`` gives the rows (masked identifiers only), totals by kind and
recipient, and the problems that block the T5 slips: a payment without a recipient (red "Fix") and
a recipient without SIN / BN (red "Fix"). Slips are built from it in N-08-T12.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import T5AccountFlag, T5Payment, T5PaymentSource, T5Recipient

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class RefreshResult:
    added: int
    removed: int
    matched: int


def flagged_accounts() -> dict[int, str]:
    return dict(
        T5AccountFlag.objects.filter(deleted_at__isnull=True).values_list("account_id", "kind")
    )


def recipients_by_contact() -> dict[int, T5Recipient]:
    return {
        r.contact_id: r
        for r in T5Recipient.objects.filter(deleted_at__isnull=True, contact__isnull=False)
    }


@transaction.atomic
def refresh_worksheet(organisation: Any, tax_year: int) -> RefreshResult:
    """Bring the ledger payments of the worksheet up to date (module docstring)."""
    from numo9.ledger.models import Book, JournalLine, JournalStatus

    with org_context(organisation):
        accounts = flagged_accounts()
        by_contact = recipients_by_contact()
        lines = (
            JournalLine.objects.filter(
                account_id__in=list(accounts),
                entry__status=JournalStatus.POSTED,
                entry__date__gte=dt.date(tax_year, 1, 1),
                entry__date__lte=dt.date(tax_year, 12, 31),
                debit__gt=0,
                book__in=[Book.BOTH, Book.ACCOUNTING],
            )
            .select_related("entry")
            .order_by("entry__date", "id")
        )
        existing = {
            p.journal_line_id: p
            for p in T5Payment.objects.select_for_update().filter(
                tax_year=tax_year, source=T5PaymentSource.LEDGER, deleted_at__isnull=True
            )
        }
        added = matched = 0
        seen: set[int] = set()
        for line in lines:
            seen.add(line.id)
            if line.id in existing:
                continue
            recipient = by_contact.get(line.contact_id) if line.contact_id else None
            payment = T5Payment(
                organisation=organisation,
                tax_year=tax_year,
                date=line.entry.date,
                kind=accounts[line.account_id],
                amount=line.debit,
                recipient=recipient,
                source=T5PaymentSource.LEDGER,
                entry=line.entry,
                journal_line_id=line.id,
                description=(line.description or line.entry.narration or "")[:200],
            )
            payment.save()
            added += 1
            matched += recipient is not None
        removed = 0
        for line_id, payment in existing.items():
            if line_id not in seen:
                payment.soft_delete()
                removed += 1
        return RefreshResult(added, removed, matched)


def payments_of(tax_year: int) -> list[T5Payment]:
    return list(
        T5Payment.objects.filter(tax_year=tax_year, deleted_at__isnull=True)
        .select_related("recipient", "entry")
        .order_by("date", "pk")
    )


def recipient_json(recipient: T5Recipient | None) -> dict[str, Any] | None:
    if recipient is None:
        return None
    return {
        "id": str(recipient.public_id),
        "name": recipient.display_name,
        "recipient_type": recipient.recipient_type,
        "recipient_type_label": str(recipient.get_recipient_type_display()),
        "identifier": recipient.identifier_masked,
        "has_identifier": recipient.has_identifier,
    }


def worksheet(organisation: Any, tax_year: int) -> dict[str, Any]:
    with org_context(organisation):
        payments = payments_of(tax_year)
        rows = []
        totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
        by_recipient: dict[str, dict[str, Any]] = {}
        problems: list[dict[str, Any]] = []
        for payment in payments:
            totals[payment.kind] += payment.amount
            rows.append(
                {
                    "id": str(payment.public_id),
                    "date": payment.date.isoformat(),
                    "kind": payment.kind,
                    "kind_label": str(payment.get_kind_display()),
                    "amount": f"{payment.amount:.2f}",
                    "source": payment.source,
                    "journal": (
                        {"id": str(payment.entry.public_id), "number": payment.entry.number}
                        if payment.entry is not None
                        else None
                    ),
                    "description": payment.description,
                    "recipient": recipient_json(payment.recipient),
                }
            )
            if payment.recipient is None:
                problems.append(
                    {
                        "level": "fix",
                        "code": "yearend.t5.no_recipient",
                        "payment": str(payment.public_id),
                        "message": _(
                            "Choose who received the %(amount)s paid on %(date)s: a T5 needs a "
                            "recipient."
                        )
                        % {"amount": f"{payment.amount:,.2f}", "date": payment.date.isoformat()},
                    }
                )
                continue
            key = str(payment.recipient.public_id)
            entry = by_recipient.setdefault(
                key,
                {
                    "recipient": recipient_json(payment.recipient),
                    "totals": defaultdict(lambda: ZERO),
                },
            )
            entry["totals"][payment.kind] += payment.amount
        for entry in by_recipient.values():
            recipient = entry["recipient"]
            if not recipient["has_identifier"]:
                problems.append(
                    {
                        "level": "fix",
                        "code": "yearend.t5.no_identifier",
                        "recipient": recipient["id"],
                        "message": _(
                            "%(name)s has no SIN or Business Number: add it before the T5 is "
                            "issued."
                        )
                        % {"name": recipient["name"]},
                    }
                )
            entry["totals"] = {k: f"{v:.2f}" for k, v in entry["totals"].items()}
        return {
            "tax_year": tax_year,
            "payments": rows,
            "totals": {k: f"{v:.2f}" for k, v in totals.items()},
            "recipients": list(by_recipient.values()),
            "problems": problems,
            "accounts": accounts_json(),
        }


def accounts_json() -> list[dict[str, Any]]:
    """The flagged accounts (active organisation)."""
    return [
        {
            "id": str(flag.public_id),
            "kind": flag.kind,
            "kind_label": str(flag.get_kind_display()),
            "account": {
                "id": str(flag.account.public_id),
                "code": flag.account.code,
                "name": flag.account.name,
            },
        }
        for flag in T5AccountFlag.objects.filter(deleted_at__isnull=True).select_related("account")
    ]
