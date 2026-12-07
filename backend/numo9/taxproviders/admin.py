"""The sandbox provider's control panel in the Django admin (P-06-T08) — platform staff only
(A-01-T15 ``OrgOwnedAdmin``: logged unscoped access, soft deletes).

- **Sandbox payments** (``StubPayment``): the list with reference, organisation, amount, stub
  status, outcome and polls; actions **Force confirmed**, **Force failed**, **Force pending** and
  **Force unknown status** — each runs the stub engine's ``force`` in the payment's organisation,
  so the next status check (poller, P-06-T13) sees it, exactly as a real provider's change would
  arrive. A payment already final is left as it is (reported).
- **Sandbox provider settings** (``StubSettings``): the controls per organisation (delay,
  outcome of new payments, fail-on-nth, fee, refuse cancellations).

The same controls exist on the command line: ``manage.py taxpayment_stub`` (demos, scripts).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from numo9.tenancy.admin import OrgOwnedAdmin
from numo9.tenancy.context import org_context

from .models import StubPayment, StubSettings

logger = logging.getLogger("numo9.taxproviders.admin")

if TYPE_CHECKING:
    from .adapters.stub import StubTaxPaymentProvider


def force_payments(queryset: Any, outcome: str, who: str = "") -> tuple[int, list[str]]:
    """Force ``outcome`` on each payment (in its organisation); (forced, refusals)."""
    from .adapters.stub import StubTaxPaymentProvider
    from .interface import ProviderError

    stub: StubTaxPaymentProvider = StubTaxPaymentProvider()
    forced, refused = 0, []
    for row in list(queryset.select_related("organisation")):
        with org_context(row.organisation):
            try:
                stub.force(row.ref, outcome)
            except ProviderError as error:
                refused.append(f"{row.ref}: {error}")
                continue
        forced += 1
        logger.warning("Sandbox payment %s forced to %s by %s", row.ref, outcome, who or "?")
    return forced, refused


def _action(outcome: str, label: str) -> Any:
    @admin.action(description=label, permissions=["change"])
    def act(model_admin: Any, request: HttpRequest, queryset: QuerySet[Any]) -> None:
        who = str(getattr(request.user, "email", "?"))
        forced, refused = force_payments(queryset, outcome, who)
        if forced:
            model_admin.message_user(request, f"{forced} sandbox payment(s) → {outcome}.")
        for line in refused:
            model_admin.message_user(request, line, level=messages.WARNING)

    act.__name__ = f"force_{outcome}"
    return act


@admin.register(StubPayment)
class StubPaymentAdmin(OrgOwnedAdmin):
    list_display = (  # type: ignore[assignment]  # narrowed by the base
        "ref",
        "organisation",
        "amount_cents",
        "raw_status",
        "outcome",
        "polls",
        "created_at",
    )
    list_filter = ("raw_status", "outcome")  # type: ignore[assignment]  # narrowed by the base
    search_fields = ("ref", "idempotency_key")
    readonly_fields = (  # type: ignore[assignment]  # narrowed by the base
        *OrgOwnedAdmin.readonly_fields,
        "ref",
        "idempotency_key",
        "request_hash",
        "amount_cents",
        "confirmation_no",
        "final_at",
        "polls",
    )
    actions = (  # type: ignore[assignment]  # narrowed by the base
        _action("confirm", "Force confirmed"),
        _action("fail", "Force failed"),
        _action("pending", "Force pending"),
        _action("unknown", "Force unknown status (needs review)"),
    )


@admin.register(StubSettings)
class StubSettingsAdmin(OrgOwnedAdmin):
    list_display = (  # type: ignore[assignment]  # narrowed by the base
        "organisation",
        "forced_outcome",
        "delay_seconds",
        "fail_on_nth",
        "fee_cents",
        "refuse_cancel",
    )
