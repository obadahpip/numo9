"""Product activation hooks (H-03-T02): run set-up code the first time an organisation is
entitled to a product.

An organisation is *activated* for a product when the product first enters its history
(``OrgProductHistory``, U-03-T05) — at the first entitlement resolution in ``full`` mode that
includes it (a package with the product, a trial, an add-on, an override). ``on_activation``
registers a handler for a product code; ``activated`` runs the handlers of the products that
just entered the history, inside the organisation's context and each in its own savepoint.

Handlers must be **idempotent**: two concurrent first resolutions can both see the product as
new. A failing handler is logged and never breaks the entitlement answer; the set-up it does
must also be reachable another way (e.g. a data migration or a lazy ``ensure_…``).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from django.db import transaction

if TYPE_CHECKING:
    from numo9.tenancy.models import Organisation

logger = logging.getLogger(__name__)

Handler = Callable[["Organisation"], None]

_HANDLERS: dict[str, list[Handler]] = {}


def on_activation(product_code: str, handler: Handler) -> None:
    """Run ``handler(organisation)`` when an organisation is first entitled to the product."""
    handlers = _HANDLERS.setdefault(product_code, [])
    if handler not in handlers:
        handlers.append(handler)


def handlers_for(product_code: str) -> tuple[Handler, ...]:
    return tuple(_HANDLERS.get(product_code, ()))


def activated(organisation: Organisation, product_codes: Iterable[str]) -> None:
    """Run the handlers of ``product_codes`` (products that just entered the history)."""
    from numo9.tenancy.context import org_context

    for code in sorted(set(product_codes)):
        for handler in handlers_for(code):
            try:
                with org_context(organisation), transaction.atomic():
                    handler(organisation)
            except Exception:
                logger.exception(
                    "entitlements.activation.failed",
                    extra={"product": code, "organisation": str(organisation.public_id)},
                )
