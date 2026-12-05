"""Helpers for the GIFI & T2 export tests (G-07)."""

from __future__ import annotations

from typing import Any

from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .asset_helpers import account


def sub_account(
    org: Organisation, parent_code: str, code: str, name: str, gifi: str | None = None
) -> Account:
    """A sub-account of template row ``parent_code`` (same type and sub-type)."""
    parent = account(org, parent_code)
    with org_context(org):
        row = Account(
            organisation=org,
            code=code,
            name_i18n={"en-ca": name},
            type=parent.type,
            subtype=parent.subtype,
            parent=parent,
            gifi_id=gifi,
        )
        row.save()
        return row


def new_account(org: Organisation, code: str, name: str, subtype: str, **values: Any) -> Account:
    """A top-level account outside the template (no GIFI unless given)."""
    from numo9.ledger.models import SUBTYPE_TYPE

    with org_context(org):
        row = Account(
            organisation=org,
            code=code,
            name_i18n={"en-ca": name},
            type=SUBTYPE_TYPE[subtype],
            subtype=subtype,
            **values,
        )
        row.save()
        return row


def post(
    org: Organisation,
    lines: list[tuple[Any, str, str]],
    *,
    book: str = "both",
    date: Any = None,
    **fields: Any,
) -> Any:
    """A posted journal of ``(account or template code, debit, credit)`` lines in ``book``."""
    import datetime as dt
    from decimal import Decimal

    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec

    with org_context(org):
        spec = JournalSpec(
            date=date or dt.date(2026, 6, 30),
            lines=tuple(
                LineSpec(
                    target if isinstance(target, Account) else account(org, target),
                    debit=Decimal(dr),
                    credit=Decimal(cr),
                    book=book,
                )
                for target, dr, cr in lines
            ),
            narration=fields.pop("narration", "Trading"),
            **fields,
        )
        return post_journal(spec, organisation=org, caller=fields.pop("caller", None))
