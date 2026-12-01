"""Document currency defaults (R-01-T07, gap-20: a currency per contact).

``document_currency(contact, requested="", existing=None)`` — the currency a sales or purchase
document is saved in:

- a currency the user chose (``requested``) — the base currency or one the organisation enabled
  (``currencies.document.currency_not_enabled`` otherwise);
- else the document's own currency when it is edited (``existing``);
- else the **contact's currency** when the organisation has it (base or enabled) — a new invoice
  for a USD customer is in USD;
- else the base currency (the contact's currency isn't turned on).

A document in another currency than the base posts converted at its rate (R-02-T03,
``numo9.currencies.conversion``).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from numo9.contacts.validators import normalise_currency

from .overrides import enabled_currencies
from .rates import base_currency


def document_currency(contact: Any, requested: str = "", existing: str | None = None) -> str:
    organisation = contact.organisation
    enabled = enabled_currencies(organisation)
    chosen = normalise_currency(requested)
    if chosen:
        if chosen not in enabled:
            raise ValidationError(
                {
                    "currency": ValidationError(
                        _("Turn on %(code)s under Currencies before using it on a document."),
                        code="currencies.document.currency_not_enabled",
                        params={"code": chosen},
                    )
                }
            )
        return chosen
    if existing:
        return existing
    own = normalise_currency(getattr(contact, "currency", ""))
    if own in enabled:
        return own
    return base_currency(organisation)
