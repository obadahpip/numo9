"""Payment preferences by level: the pay link (D-08-T06) and automatic collection (P-04-T06).

Levels, most specific first: **invoice** → **recurring invoice** (the template that generated it,
P-04 only) → **contact** → **organisation** → the default. Each level's choice is ``None`` (as the
level above) or on / off (``PaymentPreference`` rows).

- ``pay_link_setting(org, contact=, invoice=)`` / ``include_pay_link(invoice)`` / ``set_pay_link``
  — "include a pay link" (default **on**; the recurring-invoice level isn't used);
- ``auto_collect_setting(org, contact=, invoice=, template=)`` / ``collects(invoice)`` /
  ``set_auto_collect`` — "collect automatically" (default **off**).

A setting answers ``{value, effective, source, inherited}``: ``value`` the level's own choice,
``effective`` what applies, ``source`` the level it comes from (``invoice`` /
``recurring_invoice`` / ``contact`` / ``organisation`` / ``default``) and ``inherited`` what would
apply without the level's own choice. Changes are audited (``payments.pay_link_setting``,
``payments.auto_collect_setting``).
"""

from __future__ import annotations

from typing import Any

from numo9.audit.service import record
from numo9.tenancy.context import org_context

from .models import PaymentPreference

DEFAULT = True  # include the pay link
AUTO_COLLECT_DEFAULT = False

#: (source name, {"contact"|"invoice"|"recurring_template": object} — empty for the organisation)
Level = tuple[str, dict[str, Any]]


def _row(
    organisation: Any, contact: Any = None, invoice: Any = None, template: Any = None
) -> PaymentPreference | None:
    with org_context(organisation):
        found: PaymentPreference | None = PaymentPreference.objects.filter(
            organisation=organisation,
            contact=contact,
            invoice=invoice,
            recurring_template=template,
            deleted_at__isnull=True,
        ).first()
        return found


def template_of(invoice: Any) -> Any:
    """The recurring invoice that generated the invoice, if any (D-04 run)."""
    from numo9.sales.models import RecurringInvoiceRun

    with org_context(invoice.organisation):
        run = (
            RecurringInvoiceRun.objects.filter(document=invoice).select_related("template").first()
        )
        return run.template if run is not None else None


def _levels(
    contact: Any, invoice: Any, template: Any, *, with_template: bool
) -> list[tuple[str, Any, Any, Any]]:
    levels: list[tuple[str, Any, Any, Any]] = []
    if invoice is not None:
        levels.append(("invoice", None, invoice, None))
        contact = contact or invoice.contact
        if with_template and template is None:
            template = template_of(invoice)
    if with_template and template is not None:
        levels.append(("recurring_invoice", None, None, template))
        contact = contact or template.contact
    if contact is not None:
        levels.append(("contact", contact, None, None))
    levels.append(("organisation", None, None, None))
    return levels


def _setting(
    organisation: Any,
    field: str,
    default: bool,
    levels: list[tuple[str, Any, Any, Any]],
) -> dict[str, Any]:
    values = []
    for _source, contact, invoice, template in levels:
        row = _row(organisation, contact, invoice, template)
        values.append(getattr(row, field) if row is not None else None)
    own = values[0]
    inherited, inherited_source = default, "default"
    for level, value in zip(levels[1:], values[1:], strict=True):
        if value is not None:
            inherited, inherited_source = value, level[0]
            break
    if own is not None:
        return {"value": own, "effective": own, "source": levels[0][0], "inherited": inherited}
    return {
        "value": None,
        "effective": inherited,
        "source": inherited_source,
        "inherited": inherited,
    }


def _store(
    organisation: Any,
    field: str,
    value: bool | None,
    action: str,
    *,
    contact: Any = None,
    invoice: Any = None,
    template: Any = None,
    user: Any = None,
) -> None:
    with org_context(organisation):
        row = _row(organisation, contact, invoice, template)
        before = getattr(row, field) if row is not None else None
        if row is None:
            row = PaymentPreference(
                organisation=organisation,
                contact=contact,
                invoice=invoice,
                recurring_template=template,
            )
        setattr(row, field, value)
        row.save()
        target = invoice or template or contact
        level = (
            "invoice"
            if invoice
            else "recurring_invoice"
            if template
            else "contact"
            if contact
            else "organisation"
        )
        record(
            action,
            obj=target if target is not None else row,
            changes={field: [before, value]},
            meta={"level": level},
            actor=user if getattr(user, "is_authenticated", False) else None,
        )


# ---- pay link (D-08-T06) -----------------------------------------------------------------------


def pay_link_setting(organisation: Any, contact: Any = None, invoice: Any = None) -> dict[str, Any]:
    levels = _levels(contact, invoice, None, with_template=False)
    return _setting(organisation, "include_pay_link", DEFAULT, levels)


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
    _store(
        organisation,
        "include_pay_link",
        value,
        "payments.pay_link_setting",
        contact=contact,
        invoice=invoice,
        user=user,
    )
    return pay_link_setting(organisation, contact, invoice)


# ---- automatic collection (P-04-T06) -----------------------------------------------------------


def auto_collect_setting(
    organisation: Any, contact: Any = None, invoice: Any = None, template: Any = None
) -> dict[str, Any]:
    levels = _levels(contact, invoice, template, with_template=True)
    return _setting(organisation, "auto_collect", AUTO_COLLECT_DEFAULT, levels)


def collects(invoice: Any) -> bool:
    """Whether the invoice is collected automatically (invoice → recurring → contact → org)."""
    return bool(auto_collect_setting(invoice.organisation, invoice=invoice)["effective"])


def set_auto_collect(
    organisation: Any,
    value: bool | None,
    *,
    contact: Any = None,
    invoice: Any = None,
    template: Any = None,
    user: Any = None,
) -> dict[str, Any]:
    if contact is None and invoice is None and template is None and value is None:
        value = AUTO_COLLECT_DEFAULT
    _store(
        organisation,
        "auto_collect",
        value,
        "payments.auto_collect_setting",
        contact=contact,
        invoice=invoice,
        template=template,
        user=user,
    )
    return auto_collect_setting(organisation, contact, invoice, template)


# ---- retry policy (P-04-T08) -------------------------------------------------------------------

RETRIES_DEFAULT = 2
RETRY_DAYS_DEFAULT = 3
RETRIES_MAX = 5
RETRY_DAYS_MAX = 30


def retry_policy(organisation: Any) -> dict[str, int]:
    row = _row(organisation)
    retries = row.collect_retries if row is not None else None
    days = row.collect_retry_days if row is not None else None
    return {
        "retries": RETRIES_DEFAULT if retries is None else int(retries),
        "retry_days": RETRY_DAYS_DEFAULT if days is None else int(days),
    }


def set_retry_policy(organisation: Any, retries: int, retry_days: int, user: Any = None) -> None:
    with org_context(organisation):
        row = _row(organisation) or PaymentPreference(organisation=organisation)
        before = retry_policy(organisation)
        row.collect_retries, row.collect_retry_days = retries, retry_days
        row.save()
        record(
            "payments.auto_collect_retries",
            obj=row,
            changes={
                "retries": [before["retries"], retries],
                "retry_days": [before["retry_days"], retry_days],
            },
            actor=user if getattr(user, "is_authenticated", False) else None,
        )
