"""The CCA claim's feed to the corporate tax computation (G-08) and Schedule 8 (G-07), I-03.

**Stale hook** (I-03-T17) — G-08 (corporate tax) is built after I-03. What it reads from here
changes when claims are saved, posted or reopened; each such change calls ``mark_changed``, which
bumps the claim set's ``feed_version``, stamps ``changed_at`` and sends ``cca_claims_changed``
(``sender=CCAClaimSet``, ``organisation``, ``tax_year``, ``feed_version``, ``reason``). G-08 keeps
the version it computed with and asks ``is_stale(organisation, tax_year, computed_version)``: True
while the claim set has moved on, so its screen shows "out of date — recompute" and its result
can't be used until recomputed (the card's "G-08 marked stale"). Until G-08 exists nobody listens.
"""

from __future__ import annotations

from typing import Any

from django.dispatch import Signal

from numo9.tenancy.context import org_context

from .cca_models import CCAClaimSet

#: Sent after every change G-08 depends on: kwargs organisation, tax_year, feed_version, reason.
cca_claims_changed = Signal()


def mark_changed(claims: CCAClaimSet, reason: str) -> int:
    """Bump the claim set's data version (inside the caller's transaction) and tell listeners."""
    from django.db.models import F
    from django.utils import timezone

    now = timezone.now()
    with org_context(claims.organisation):
        CCAClaimSet._base_manager.filter(pk=claims.pk).update(
            feed_version=F("feed_version") + 1, changed_at=now
        )
        version = int(
            CCAClaimSet._base_manager.filter(pk=claims.pk)
            .values_list("feed_version", flat=True)
            .get()
        )
    claims.feed_version, claims.changed_at = version, now
    cca_claims_changed.send(
        sender=CCAClaimSet,
        organisation=claims.organisation,
        tax_year=claims.tax_year,
        feed_version=version,
        reason=reason,
    )
    return version


def is_stale(organisation: Any, tax_year: int, computed_version: int | None) -> bool:
    """Whether a result computed with ``computed_version`` of the year's claims is out of date
    (no result yet → stale when the year has claims)."""
    with org_context(organisation):
        current = (
            CCAClaimSet.objects.filter(tax_year=tax_year)
            .values_list("feed_version", flat=True)
            .first()
        )
    if current is None:
        return False
    return computed_version is None or computed_version < current


__all__ = ["cca_claims_changed", "is_stale", "mark_changed"]
