"""How an audit event reads: labels for actions, record types and fields (A-04-T07).

One shape for the viewer, the record history drawer and the exports. Labels are translated into
the request's language (backend gettext catalogues); the raw keys stay alongside them so clients
can filter and link.
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.utils.functional import Promise
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _

from .batch import SUMMARY_ACTION, SUMMARY_TYPE
from .models import AuditEvent

#: Longest text value shown in a list row; the event's detail shows it whole.
LIST_VALUE_CHARS = 200

VERB_LABELS: dict[str, Promise] = {
    "created": _("Created"),
    "updated": _("Edited"),
    "deleted": _("Deleted"),
    "restored": _("Restored"),
}

ACTION_LABELS: dict[str, Promise] = {
    SUMMARY_ACTION: _("Bulk operation"),
    "audit.log.exported": _("Audit log exported"),
    # S-03-T05 / M-01-T08: a masked value (SIN, bank account) shown in full — never the value.
    "security.value.revealed": _("Hidden value revealed"),
    "auth.login.succeeded": _("Signed in"),
    "auth.login.failed": _("Sign-in failed"),
    "auth.login.locked": _("Sign-in refused: account locked"),
    "auth.logout": _("Signed out"),
    "auth.2fa.failed": _("Two-step verification failed"),
    "auth.2fa.enabled": _("Two-step verification turned on"),
    "auth.2fa.disabled": _("Two-step verification turned off"),
    "auth.recovery_codes.created": _("Recovery codes created"),
    "auth.recovery_codes.regenerated": _("Recovery codes replaced"),
    "auth.recovery_codes.removed": _("Recovery codes removed"),
    "mobile.device.registered": _("Mobile device signed in"),  # Y-01-T14
    "mobile.device.revoked": _("Mobile device signed out"),
    "mobile.release_policy.updated": _("Supported app versions changed"),  # Y-01-T15
    "mobile.push.test_sent": _("Test push notification sent"),  # Y-01-T26
    "tenancy.invitation.created": _("Invitation sent"),
    "tenancy.invitation.resent": _("Invitation sent again"),
    "tenancy.invitation.revoked": _("Invitation cancelled"),
    "tenancy.invitation.accepted": _("Invitation accepted"),
    "role.created": _("Role created"),
    "role.updated": _("Role edited"),
    "role.deleted": _("Role deleted"),
    "role.assigned": _("Role given"),
    "role.unassigned": _("Role removed"),
    "member.main_role_changed": _("Main role changed"),
    "member.removed": _("Removed from the organisation"),
    "limit.created": _("Approval limit set"),
    "limit.updated": _("Approval limit changed"),
    "limit.deleted": _("Approval limit removed"),
    "access_request.created": _("Access requested"),
    "access_request.closed": _("Access request closed"),
    "ledger.account.renumbered": _("Account renumbered"),
    "ledger.journalentry.posted": _("Journal posted"),
    "ledger.journalentry.reversed": _("Journal reversed"),
    "ledger.journalentry.type_changed": _("Journal type changed"),
    "ledger.journalentry.override": _("Posted below zero, with a reason"),
    "banking.banktransfer.created": _("Transfer recorded"),
    "banking.reconciliation.matched": _("Statement line reconciled"),
    "banking.reconciliation.unreconciled": _("Reconciliation undone"),
    "ledger.journalentry.auto_reversed": _("Reversed automatically on its reversal date"),
    "files.document.quarantined": _("File quarantined: a virus was found"),
    "files.document.duplicate_received": _("Same file received again"),
    "files.document.downloaded": _("File opened"),
    "files.inbound.processed": _("Email received"),
    "platform.impersonation.started": _("Numo9 support signed in as this user"),
    "bulk.group.applied": _("Groups changed in a bulk action"),
    "bulk.tags.applied": _("Tags changed in a bulk action"),
    "bulk.staff.applied": _("Assigned staff changed in a bulk action"),
    "bulk.settings.applied": _("Settings changed in a bulk action"),
    "bulk.message.applied": _("Message sent in a bulk action"),
    "bulk.export.applied": _("Included in a bulk export"),
    "platform.impersonation.ended": _("Numo9 support session ended"),
    "founding.slot.allocated": _("Founding place given"),
    "founding.slot.released": _("Founding place released"),
    "items.item.archived": _("Item archived"),
    "items.item.reactivated": _("Item made active again"),
    "inventory.accounts.provisioned": _("Inventory accounts created"),
    "inventory.location.archived": _("Location archived"),
    "inventory.location.reactivated": _("Location made active again"),
    "inventory.location.made_default": _("Made the default location"),
    "inventory.stockadjustment.posted": _("Stock adjustment posted"),
    "inventory.stockadjustment.reversed": _("Stock adjustment reversed"),
    "inventory.stocktransfer.posted": _("Stock transfer posted"),
    "inventory.stocktransfer.reversed": _("Stock transfer reversed"),
    "finance.loan.accounts_provisioned": _("Loan accounts created"),
    "finance.loan.disbursed": _("Loan disbursed"),
    "finance.loan.opened": _("Existing loan's balance recorded"),
    "finance.loan.drawn": _("Drawn on the line of credit"),
    "finance.loan.repaid": _("Line of credit repaid"),
    "finance.loan.status_changed": _("Loan status changed"),
    "finance.loan.archived": _("Loan archived"),
    "finance.loan.restored": _("Loan brought back"),
    "finance.loan.payment_posted": _("Loan payment posted"),
    "finance.loan.payment_held": _("Loan payment held"),
    "finance.loan.payment_overdue": _("Loan payment overdue"),
    "finance.loan.interest_accrued": _("Loan interest accrued"),
    "finance.loan.bank_match_confirmed": _("Bank line confirmed as a loan payment"),
    "finance.loan.statement_interest_posted": _("Line of credit statement interest posted"),
    "assets.fixed_asset.registered": _("Asset registered"),
    "assets.depreciation_run.posted": _("Depreciation run posted"),
    "assets.depreciation_run.rolled_back": _("Depreciation run rolled back"),
    "assets.cca_claim.posted": _("CCA claim posted to the tax book"),
    "assets.cca_claim.reopened": _("CCA claim reopened"),
}

TYPE_LABELS: dict[str, Promise] = {
    SUMMARY_TYPE: _("Bulk operation"),
    "audit.Log": _("Audit log"),
    "accounts.User": _("User"),
}


def _model(object_type: str) -> type[models.Model] | None:
    try:
        return apps.get_model(object_type)
    except (LookupError, ValueError):
        return None


def _humanise(key: str) -> str:
    return capfirst(key.replace("_", " ").replace(".", " ").strip()) or key


def action_label(action: str) -> str:
    if action in ACTION_LABELS:
        return str(ACTION_LABELS[action])
    verb = action.rsplit(".", 1)[-1]
    if verb in VERB_LABELS:
        return str(VERB_LABELS[verb])
    return _humanise(verb)


def action_verb(action: str) -> str:
    verb = action.rsplit(".", 1)[-1]
    return verb if verb in VERB_LABELS else "other"


def type_label(object_type: str) -> str:
    if not object_type:
        return ""
    if object_type in TYPE_LABELS:
        return str(TYPE_LABELS[object_type])
    model = _model(object_type)
    if model is not None:
        return str(capfirst(model._meta.verbose_name))
    return _humanise(object_type.rsplit(".", 1)[-1])


def field_label(object_type: str, name: str) -> str:
    model = _model(object_type)
    if model is not None:
        try:
            return str(capfirst(model._meta.get_field(name).verbose_name))  # type: ignore[union-attr]
        except (FieldDoesNotExist, AttributeError):
            pass
    return _humanise(name)


def _shorten(value: Any) -> Any:
    if isinstance(value, str) and len(value) > LIST_VALUE_CHARS:
        return {"truncated": True, "text": value[:LIST_VALUE_CHARS], "length": len(value)}
    if isinstance(value, dict) and value.get("truncated"):
        text = str(value.get("text", ""))[:LIST_VALUE_CHARS]
        return {"truncated": True, "text": text, "length": value.get("length", len(text))}
    return value


def changes_data(event: AuditEvent, *, full: bool) -> list[dict[str, Any]]:
    rows = []
    for name, pair in sorted((event.changes or {}).items()):
        old, new = (pair + [None, None])[:2] if isinstance(pair, list) else (None, pair)
        if not full:
            old, new = _shorten(old), _shorten(new)
        masked = isinstance(old, dict) and old.get("masked") is True
        rows.append(
            {
                "field": name,
                "label": field_label(event.object_type, name),
                "old": old,
                "new": new,
                "masked": masked,
            }
        )
    return rows


#: How the app's platforms read in "via Numo9 iOS 1.0.0" (Y-01-T33).
CLIENT_PLATFORMS = {"ios": "iOS", "android": "Android"}


def via_label(meta: Any) -> str | None:
    """ "via Numo9 iOS 1.0.0" for an event made from the Numo9 app (``meta.client``), else None."""
    client = (meta or {}).get("client") if isinstance(meta, dict) else None
    if not isinstance(client, dict) or client.get("channel") != "mobile":
        return None
    platform = CLIENT_PLATFORMS.get(str(client.get("platform", "")), "")
    name = " ".join(p for p in ("Numo9", platform, str(client.get("app_version") or "")) if p)
    return str(_("via %(client)s")) % {"client": name}


def _person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"id": str(user.public_id), "name": user.name, "email": user.email}


def event_data(event: AuditEvent, *, full: bool = False) -> dict[str, Any]:
    """An event as the API returns it (``full``: whole values, for the event's detail)."""
    data: dict[str, Any] = {
        "id": str(event.public_id),
        "at": event.created_at.isoformat(),
        "action": event.action,
        "action_label": action_label(event.action),
        "verb": action_verb(event.action),
        "actor": {
            "kind": event.actor_kind,
            "label": event.actor_label,
            "user": _person(event.actor_user) if event.actor_user_id else None,
            "impersonator": _person(event.impersonator) if event.impersonator_id else None,
            # Y-01-T33: "via Numo9 iOS 1.0.0" when made from the app; null otherwise.
            "via": via_label(event.meta),
            # N-10-T04: practice staff acting in the organisation, on behalf of their practice.
            "on_behalf_of": (event.meta or {}).get("on_behalf_of")
            if event.organisation_id is not None
            else None,
        },
        "record": {
            "type": event.object_type,
            "type_label": type_label(event.object_type),
            "id": event.object_id,
            "label": event.object_label,
        },
        "changes": changes_data(event, full=full),
        "ip": event.ip,
        "device": event.user_agent,
        "request_id": event.request_id,
        "batch_id": str(event.batch_id) if event.batch_id else None,
        "is_batch_summary": event.action == SUMMARY_ACTION,
    }
    data["meta"] = event.meta
    if full:
        data["hash"] = event.hash
        data["prev_hash"] = event.prev_hash
    return data
