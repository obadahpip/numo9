"""Where an asset's cost was posted (I-01-T10, T11): its bill line or journal line.

An asset is registered **without posting anything** — its cost is already in the general ledger,
posted by the supplier bill (E-02) or a journal (C-02/C-03). The register links the asset to that
line so the register ties to the GL (I-01-T13) and each side shows the other:

- ``FixedAsset.source_bill_line`` ↔ ``BillLine.fixed_assets``;
- ``FixedAsset.source_entry`` + ``source_line_id`` ↔ ``JournalEntry.fixed_assets``.

Rules (each refusal an ``AssetsError`` with a named field and a stable code):

- a bill line must be on a **posted** bill of the organisation (awaiting payment, partially paid
  or paid — not a draft, whose lines are rewritten on every save, and not a void bill):
  ``assets.asset.source_bill_not_posted``; a journal line must be on a posted journal and be a
  debit (``assets.asset.source_entry_not_posted`` / ``source_line_not_debit``);
- the line must be coded to the asset type's **cost account** — that is where the register
  reconciles (``assets.asset.source_account``);
- the registered assets of one line can't cost more than the line put on the account
  (``assets.asset.source_overallocated``): ``bill_line_cost(line)`` is the line's amount net of
  the tax it can claim back (net + non-recoverable tax, e.g. PST), in the organisation's currency
  at the bill's exchange rate (R-02); a journal line's cost is its debit.

``assert_bill_voidable(bill)`` — a posted bill whose lines carry registered assets can't be voided
(edge case "deleted bill that created an asset — blocked while the asset is registered"): the
purchases void calls it before reversing the bill's journal.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils.translation import gettext as _

from .models import AssetsError, AssetStatus, FixedAsset

ZERO = Decimal("0.00")
#: Bill statuses an asset may link to: posted and not void.
LINKABLE_BILL_STATUSES = ("awaiting_payment", "partially_paid", "paid")
IN_REGISTER = (AssetStatus.REGISTERED, AssetStatus.DISPOSED)


def bill_line_cost(line: Any) -> Decimal:
    """What ``line`` put on its account (module docstring), in the organisation's currency."""
    from numo9.currencies.conversion import is_foreign, to_base
    from numo9.purchases.bills import itc_split
    from numo9.tenancy.context import org_context

    bill = line.document
    with org_context(bill.organisation):
        siblings = list(bill.lines.order_by("position", "pk").values_list("pk", flat=True))
        split = itc_split(bill)
    figures = split[siblings.index(line.pk)]
    amount = Decimal(line.net) + Decimal(figures["cost"])
    from numo9.orgsettings.service import get_settings

    base = get_settings(bill.organisation).base_currency or "CAD"
    if is_foreign(bill.currency, base):
        return to_base(amount, Decimal(bill.exchange_rate))
    return amount.quantize(Decimal("0.01"))


def journal_line(entry: Any, line_id: int) -> Any:
    """The line ``line_id`` of journal ``entry`` (None when the entry has no such line)."""
    from numo9.ledger.models import JournalLine

    return JournalLine._base_manager.filter(
        organisation_id=entry.organisation_id, entry=entry, id=line_id
    ).first()


def allocated(asset: FixedAsset) -> Decimal:
    """What the other registered assets of the asset's source line already cost."""
    others = FixedAsset._base_manager.filter(
        organisation_id=asset.organisation_id, status__in=IN_REGISTER, deleted_at__isnull=True
    ).exclude(pk=asset.pk)
    if asset.source_bill_line_id is not None:
        others = others.filter(source_bill_line_id=asset.source_bill_line_id)
    elif asset.source_entry_id is not None:
        others = others.filter(
            source_entry_id=asset.source_entry_id, source_line_id=asset.source_line_id
        )
    else:
        return ZERO
    total: Decimal = others.aggregate(total=Sum("cost"))["total"] or ZERO
    return total


def check_source(asset: FixedAsset) -> None:
    """Refuse a source line the asset can't be registered against (module docstring)."""
    from numo9.ledger.models import LOCKED_STATUSES

    cost_account_id = asset.asset_type.cost_account_id
    if asset.source_bill_line_id is not None:
        line = asset.source_bill_line
        assert line is not None  # noqa: S101 — the id is set
        bill = line.document
        if bill.organisation_id != asset.organisation_id or bill.deleted_at is not None:
            raise AssetsError.on(
                "source_bill_line", _("That bill line doesn't exist."), "assets.asset.source"
            )
        if bill.status not in LINKABLE_BILL_STATUSES:
            raise AssetsError.on(
                "source_bill_line",
                _("Approve the bill first: an asset is registered against a posted bill."),
                "assets.asset.source_bill_not_posted",
            )
        if line.account_id != cost_account_id:
            raise AssetsError.on(
                "source_bill_line",
                _(
                    "The bill line is coded to %(line)s, not to %(account)s, the cost account of "
                    "%(type)s: recode the line or choose another asset type."
                )
                % {
                    "line": str(line.account) if line.account_id else _("no account"),
                    "account": str(asset.asset_type.cost_account),
                    "type": asset.asset_type.name,
                },
                "assets.asset.source_account",
            )
        available = bill_line_cost(line)
        field = "source_bill_line"
    elif asset.source_entry_id is not None:
        entry = asset.source_entry
        assert entry is not None and asset.source_line_id is not None  # noqa: S101
        line = journal_line(entry, asset.source_line_id)
        if entry.organisation_id != asset.organisation_id or line is None:
            raise AssetsError.on(
                "source_entry", _("That journal line doesn't exist."), "assets.asset.source"
            )
        if entry.status not in LOCKED_STATUSES:
            raise AssetsError.on(
                "source_entry",
                _("Post the journal first: an asset is registered against a posted journal."),
                "assets.asset.source_entry_not_posted",
            )
        if line.account_id != cost_account_id:
            raise AssetsError.on(
                "source_entry",
                _("The journal line is coded to %(line)s, not to %(account)s.")
                % {"line": str(line.account), "account": str(asset.asset_type.cost_account)},
                "assets.asset.source_account",
            )
        if Decimal(line.debit) <= 0:
            raise AssetsError.on(
                "source_entry",
                _("Choose the journal line that debits the asset's cost."),
                "assets.asset.source_line_not_debit",
            )
        available = Decimal(line.debit)
        field = "source_entry"
    else:
        return
    used = allocated(asset)
    if used + Decimal(asset.cost) > available:
        raise AssetsError.on(
            field,
            _(
                "The line put %(available)s on the account and its other assets already cost "
                "%(used)s: this asset can cost %(left)s at most."
            )
            % {
                "available": f"{available:,.2f}",
                "used": f"{used:,.2f}",
                "left": f"{max(available - used, ZERO):,.2f}",
            },
            "assets.asset.source_overallocated",
        )


def assets_of_bill(bill: Any) -> list[FixedAsset]:
    """The live assets created from ``bill``'s lines."""
    return list(
        FixedAsset._base_manager.filter(
            organisation_id=bill.organisation_id,
            source_bill_line__document=bill,
            deleted_at__isnull=True,
        ).order_by("number")
    )


def assert_bill_voidable(bill: Any) -> None:
    """Refuse voiding a bill whose lines carry registered assets (module docstring)."""
    from numo9.purchases.bill_posting import BillRefused

    registered = [a for a in assets_of_bill(bill) if a.status in IN_REGISTER]
    if registered:
        raise BillRefused(
            _("%(bill)s can't be voided: %(why)s"),
            code="purchases.bill.not_voidable",
            params={
                "bill": str(bill),
                "why": _(
                    "fixed assets are registered from it (%(assets)s) — remove them from the "
                    "register first."
                )
                % {"assets": ", ".join(a.number for a in registered)},
            },
        )
