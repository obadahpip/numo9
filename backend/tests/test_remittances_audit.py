"""N-07-T14 — the remittance events in the audit viewer: labels (EN and FR) and
``?scope=remittances``."""

from __future__ import annotations

from django.utils import translation

from numo9.audit.presenter import action_label
from numo9.audit.query import SCOPES


def test_audit_viewer_labels_and_scope() -> None:
    assert action_label("remittances.remittance.payment_recorded") == "Remittance payment recorded"
    assert action_label("remittances.remittance.recalculated") == (
        "Remittance recalculated after payment"
    )
    with translation.override("fr-ca"):
        assert action_label("remittances.remittance.overdue") == "Versement en retard"
    assert set(SCOPES["remittances"]) == {
        "remittances.Remittance",
        "remittances.RemitterProfile",
        "remittances.RemittancePayment",
    }
