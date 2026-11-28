"""F-05-T16 — reconciliation audit hooks and i18n.

Audit: through the API, turning reconciliation on is an audited edit of the bank account
(``is_reconciled_tracking``); a match records ``banking.reconciliation.matched`` (both sides); the
reconcile screen's Undo records ``banking.reconciliation.unreconciled`` with the reason "Undone";
the audit log names them ("Statement line reconciled", "Reconciliation undone").

i18n: every message id of the reconcile screens is in both frontend catalogues, and the fr-CA
text is French (not the English placeholder) except where the two are the same by nature
(placeholders only, "Description", "PDF")."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label
from numo9.tenancy.context import org_context
from tests.reconciliation_helpers import books, ledger_ref, line, money

pytestmark = pytest.mark.django_db
ROOT = Path(__file__).resolve().parents[2]
SECTIONS = ("reconcile", "reconcileSettings", "reconcileFind", "reconcileSplit", "reconcileReport")
SAME_IN_FRENCH = {
    "reconcile.description",
    "reconcile.lineLabel",
    "reconcile.suggestionLedger",
    "reconcile.suggestionMeta",
    "reconcile.toastRegion",
    "reconcileFind.colContact",
    "reconcileFind.colDate",
    "reconcileFind.colDocument",
    "reconcileFind.kindLedger",
    "reconcileReport.colDate",
    "reconcileReport.colDescription",
    "reconcileReport.exportPdf",
    "reconcileReport.exportXlsx",
}


def test_settings_match_and_undo_are_audited() -> None:
    made = books()
    bank = made["bank"]
    client = Client()
    client.force_login(made["owner"])
    base = f"/api/v1/o/{made['org'].public_id}/bank-accounts/{bank.public_id}/reconcile"

    off = client.patch(f"{base}/settings", {"enabled": False}, content_type="application/json")
    assert off.status_code == 200
    with org_context(made["org"]):
        edit = (
            AuditEvent.objects.filter(object_id=str(bank.public_id)).order_by("-created_at").first()
        )
    assert edit is not None
    assert "is_reconciled_tracking" in json.dumps(edit.changes)
    client.patch(f"{base}/settings", {"enabled": True}, content_type="application/json")

    txn = money(made, "receive", "250.00")
    stmt = line(made, "250.00", "E-TRANSFER")
    made_match = client.post(
        f"{base}/match",
        {"statement_lines": [str(stmt.public_id)], "ledger_lines": [ledger_ref(made, txn)]},
        content_type="application/json",
    ).json()
    with org_context(made["org"]):
        matched = AuditEvent.objects.get(action="banking.reconciliation.matched")
    assert matched.meta["statement_lines"] == [str(stmt.public_id)]
    assert matched.meta["ledger_lines"] == [ledger_ref(made, txn)]

    undone = client.post(
        f"{base}/unreconcile",
        {"match": made_match["id"], "reason": "Undone"},
        content_type="application/json",
    )
    assert undone.status_code == 200
    with org_context(made["org"]):
        event = AuditEvent.objects.get(action="banking.reconciliation.unreconciled")
    assert event.meta["reason"] == "Undone"
    assert event.actor_user_id == made["owner"].pk

    log = client.get(
        f"/api/v1/o/{made['org'].public_id}/audit/events",
        {"action": "banking.reconciliation.matched,banking.reconciliation.unreconciled"},
    ).json()["results"]
    assert {row["action_label"] for row in log} == {
        "Statement line reconciled",
        "Reconciliation undone",
    }
    assert action_label("banking.reconciliation.matched") == "Statement line reconciled"


@pytest.mark.parametrize("locale", ["en-CA", "fr-CA"])
def test_reconcile_keys_are_in_both_frontend_catalogues(locale: str) -> None:
    def load(name: str) -> dict[str, Any]:
        data: dict[str, Any] = json.loads(
            (ROOT / "frontend" / "messages" / f"{name}.json").read_text("utf-8")
        )
        banking: dict[str, Any] = data["banking"]
        return banking

    en, other = load("en-CA"), load(locale)
    for section in SECTIONS:
        assert set(other[section]) == set(en[section]), section
        if locale == "fr-CA":
            for key, text in en[section].items():
                if f"{section}.{key}" not in SAME_IN_FRENCH:
                    assert other[section][key] != text, f"{section}.{key} is not translated"
