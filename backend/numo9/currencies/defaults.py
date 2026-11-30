"""Document currency defaults (R-01-T07, gap-20: a currency per contact).

``document_currency(contact, requested="", existing=None)`` — the currency a sales or purchase
document is saved in:

- a currency the user chose (``requested``) — the base currency or one the organisation enabled
  (``currencies.document.currency_not_enabled`` otherwise);
- else the document's own currency when it is edited (``existing``);
- else the **contact's currency** when the organisation has it (base or enabled) — a new invoice
  for a USD customer is in USD;
- else the base currency (the contact's currency isn't turned on).

Until foreign-currency posting (R-02) exists, approving a document in another currency than the
base is refused (``assert_base_currency``): its amounts would otherwise reach the ledger
unconverted.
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


def assert_base_currency(document: Any, refuse: Any, code: str) -> None:
    """Raise ``refuse(message, code, …)`` when ``document`` isn't in the base currency."""
    base = base_currency(document.organisation)
    if document.currency != base:
        raise refuse(
            _(
                "%(document)s is in %(currency)s. Approving documents in a currency other than "
                "%(base)s isn't available yet: change its currency to %(base)s to approve it now."
            ),
            code,
            document=str(document),
            currency=document.currency,
            base=base,
        )
