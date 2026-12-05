"""The corporate tax computation's disclaimer and attestation (G-08-T20). Original Numo9 copy.

Numo9 (Gray Matter AI) supplies accounting software, not tax advice. Every computation that no
accountant has confirmed is labelled **Estimate for accountant review**; confirming requires the
accountant to tick the attestation, and the confirmation is audited with who, when, the version,
the totals, the provision journal and the attestation text (``corptax.computation.confirmed``).
``DISCLAIMER_VERSION`` is stored with each confirmation so a later wording change never rewrites
what someone attested to.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

#: Bump when the wording below changes (kept with every confirmation in the audit log).
DISCLAIMER_VERSION = "2026-12-1"


def disclaimer() -> dict[str, Any]:
    """The disclaimer shown beside every computation (screen, API)."""
    return {
        "version": DISCLAIMER_VERSION,
        "title": _("About this computation"),
        "body": _(
            "Numo9 is accounting software; it does not give tax advice. This computation applies "
            "published rates and the rules described in the accountant guide to the figures in "
            "your books. Until an accountant confirms it, it is an estimate for accountant review "
            "and must not be filed or relied on as a tax return."
        ),
        "rates": _(
            "Federal and provincial rates and business limits are stored as data with their "
            "source and effective dates; they were seeded from published tables and are waiting "
            "for the client's confirmation."
        ),
        "not_included": _(
            "Not included: refundable taxes on investment income (Part I refundable portion, "
            "Part IV), the general rate income pool and dividend refunds, tax credits (for "
            "example SR&ED and the Ontario credits), minimum taxes, capital taxes, the Quebec "
            "5,500-hour test, the manufacturing and processing deduction, other provincial "
            "surtaxes, and amounts the books don't hold (associated corporations' income, "
            "taxable capital)."
        ),
    }


def attestation_text() -> str:
    """What the accountant attests by confirming (stored with the audit event)."""
    return str(
        _(
            "I reviewed this computation and its inputs. Numo9 provides software, not tax advice; "
            "I confirm it as the accountant responsible."
        )
    )


__all__ = ["DISCLAIMER_VERSION", "attestation_text", "disclaimer"]
