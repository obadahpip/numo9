"""Pay-link settings (D-08-T06): organisation default, contact override, per-invoice toggle.

``include_pay_link(invoice)`` — whether the invoice's emails and PDF carry its chain pay link: the
invoice's own choice, else its contact's, else the organisation's default, else **on**.
``pay_link_setting(organisation, contact=None, invoice=None)`` → ``{value, effective, source,
inherited}``: ``value`` the level's own choice (``None`` = inherit), ``effective`` what applies,
``source`` the level it comes from (``invoice`` / ``contact`` / ``organisation`` / ``default``) and
``inherited`` what would apply without the level's own choice (the screens' "use default (on)").
``set_pay_link(organisation, value, contact=None, invoice=None, user=None)`` stores a level's choice
(``None`` on a contact or invoice = back to inheriting) and audits ``payments.pay_link_setting``.
"""

from __future__ import annotations

from typing import Any

from numo9.audit.service import record
from numo9.tenancy.context import org_context

from .models import PaymentPreference

DEFAULT = True


def _row(organisation: Any, contact: Any = None, invoice: Any = None) -> PaymentPreference | None:
    with org_context(organisation):
        found: PaymentPreference | None = PaymentPreference.objects.filter(
            organisation=organisation,
            contact=contact,
            invoice=invoice,
            deleted_at__isnull=True,
        ).first()
        return found


def _chain(organisation: Any, contact: Any, invoice: Any) -> list[tuple[str, Any, Any]]:
    levels: list[tuple[str, Any, Any]] = []
    if invoice is not None:
        levels.append(("invoice", None, invoice))
        contact = contact or invoice.contact
    if contact is not None:
        levels.append(("contact", contact, None))
    levels.append(("organisation", None, None))
    return levels


def pay_link_setting(organisation: Any, contact: Any = None, invoice: Any = None) -> dict[str, Any]:
    levels = _chain(organisation, contact, invoice)
    values = []
    for _source, who, document in levels:
        row = _row(organisation, who, document)
        values.append(row.include_pay_link if row is not None else None)
    own = values[0]
    inherited, inherited_source = DEFAULT, "default"
    for (source, _who, _document), value in zip(levels[1:], values[1:], strict=True):
        if value is not None:
            inherited, inherited_source = value, source
            break
    if own is not None:
        return {"value": own, "effective": own, "source": levels[0][0], "inherited": inherited}
    return {
        "value": None,
        "effective": inherited,
        "source": inherited_source,
        "inherited": inherited,
    }


def include_pay_link(invoice: Any) -> bool:
    return bool(pay_link_setting(invoice.organisation, invoice=invoice)["effective"])


def set_pay_link(
    organisation: Any,
    value: bool | None,
    *,
    contact: Any = None,
    invoice: Any = None,
    user: Any = None,
) -> dict[str, Any]:
    if contact is None and invoice is None and value is None:
        value = DEFAULT  # the organisation's default is always a choice
    with org_context(organisation):
        row = _row(organisation, contact, invoice)
        before = row.include_pay_link if row is not None else None
        if row is None:
            row = PaymentPreference(organisation=organisation, contact=contact, invoice=invoice)
        row.include_pay_link = value
        row.save()
        target = invoice or contact
        record(
            "payments.pay_link_setting",
            obj=target if target is not None else row,
            changes={"include_pay_link": [before, value]},
            meta={"level": "invoice" if invoice else "contact" if contact else "organisation"},
            actor=user if getattr(user, "is_authenticated", False) else None,
        )
    return pay_link_setting(organisation, contact, invoice)


def set_auto_collect(
    organisation: Any,
    value: bool | None,
    *,
    contact: Any = None,
    invoice: Any = None,
    user: Any = None,
) -> None:
    """Store a level's "collect automatically" choice (P-04; inheritance and API in P-04-T06)."""
    with org_context(organisation):
        row = _row(organisation, contact, invoice)
        before = row.auto_collect if row is not None else None
        if row is None:
            row = PaymentPreference(organisation=organisation, contact=contact, invoice=invoice)
        row.auto_collect = value
        row.save()
        target = invoice or contact
        record(
            "payments.auto_collect_setting",
            obj=target if target is not None else row,
            changes={"auto_collect": [before, value]},
            meta={"level": "invoice" if invoice else "contact" if contact else "organisation"},
            actor=user if getattr(user, "is_authenticated", False) else None,
        )
