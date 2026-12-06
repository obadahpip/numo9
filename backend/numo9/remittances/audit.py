"""Audit viewer labels and scope of remittances (N-07-T14, A-04).

The events themselves are written where they happen: ``remittances.remittance.recalculated``
(aggregation, an amount changed after a payment), ``remittances.remittance.<status>`` (status
machine: due / overdue / paid / open), ``remittances.remittance.payment_recorded`` (payments);
profiles and payments also get the generic created / updated / deleted diffs (``AuditedModel``).
``ACTIONS`` and ``SCOPE_TYPES`` are registered in ``RemittancesConfig.ready``: labelled events
and ``?scope=remittances`` in the audit viewer.
"""

from __future__ import annotations

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

ACTIONS: dict[str, Promise] = {
    "remittances.remittance.recalculated": _("Remittance recalculated after payment"),
    "remittances.remittance.open": _("Remittance open again"),
    "remittances.remittance.due": _("Remittance due"),
    "remittances.remittance.overdue": _("Remittance overdue"),
    "remittances.remittance.paid": _("Remittance paid"),
    "remittances.remittance.payment_recorded": _("Remittance payment recorded"),
}

SCOPE_TYPES: tuple[str, ...] = (
    "remittances.Remittance",
    "remittances.RemitterProfile",
    "remittances.RemittancePayment",
)
