"""Base currency lock (R-01-T06).

Every organisation keeps its books in one **base currency** (``OrganisationSettings
.base_currency``, CAD by default). It can be changed only **until the first posting**: once a
journal entry has been posted (posted or since reversed), amounts in the ledger are in that
currency and changing it would re-denominate them, so the change is refused with the reason —
the date and number of the first posted entry. Foreign currencies are still added with
``OrgCurrency`` (R-01-T01) at any time.

- ``first_posting(organisation)`` — the first posted journal entry, or None;
- ``base_currency_locked(organisation)`` — whether the base currency is locked;
- ``change_base_currency(organisation, code, user=None)`` — the one supported way to change it
  (audited by the settings row's field diff); refused with ``currencies.base.locked``, or
  ``currencies.base.enabled_foreign`` when the code is one of the organisation's enabled foreign
  currencies (turn it off first), or ``contacts.currency.invalid`` for an unknown code.

``OrganisationSettings.clean`` calls ``check_base_change`` so a save that changes the base
currency after the first posting is refused too, whatever path it takes.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from numo9.contacts.validators import normalise_currency, validate_currency
from numo9.tenancy.context import org_context

POSTED_STATUSES = ("posted", "reversed")


def first_posting(organisation: Any) -> Any:
    """The organisation's first posted journal entry (posted or reversed since), or None."""
    from numo9.ledger.models import JournalEntry

    with org_context(organisation):
        return (
            JournalEntry.objects.filter(status__in=POSTED_STATUSES)
            .order_by("posted_at", "date", "pk")
            .only("pk", "number", "date", "posted_at")
            .first()
        )


def base_currency_locked(organisation: Any) -> bool:
    return first_posting(organisation) is not None


def locked_error(organisation: Any, current: str) -> ValidationError | None:
    entry = first_posting(organisation)
    if entry is None:
        return None
    from numo9.documents.formatting import format_date

    return ValidationError(
        {
            "base_currency": ValidationError(
                _(
                    "The base currency stays %(code)s: journal %(number)s was posted on "
                    "%(date)s, so the ledger is in %(code)s. You can still turn on other "
                    "currencies for invoices, bills and bank accounts."
                ),
                code="currencies.base.locked",
                params={
                    "code": current,
                    "number": entry.number if entry.number is not None else "—",
                    "date": format_date(entry.date),
                },
            )
        }
    )


def check_base_change(organisation: Any, current: str, new: str) -> None:
    """Refuse ``current`` → ``new`` once the organisation has posted (``ValidationError``)."""
    if new == current:
        return
    error = locked_error(organisation, current)
    if error is not None:
        raise error


def change_base_currency(organisation: Any, code: str, *, user: Any = None) -> Any:
    """Change the base currency before the first posting (module docstring)."""
    from numo9.orgsettings.service import get_settings

    from .models import OrgCurrency

    new = normalise_currency(code)
    try:
        validate_currency(new)
    except ValidationError as error:
        raise ValidationError({"base_currency": error}) from None
    with org_context(organisation):
        settings = get_settings(organisation)
        current = settings.base_currency
        if new == current:
            return settings
        check_base_change(organisation, current, new)
        if OrgCurrency.objects.filter(
            deleted_at__isnull=True, is_enabled=True, currency=new
        ).exists():
            raise ValidationError(
                {
                    "base_currency": ValidationError(
                        _("%(code)s is turned on as a foreign currency: turn it off first."),
                        code="currencies.base.enabled_foreign",
                        params={"code": new},
                    )
                }
            )
        settings.base_currency = new
        settings.save(update_fields=["base_currency", "updated_at"])
        return settings
