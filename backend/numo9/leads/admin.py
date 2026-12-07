"""Django admin of lead capture (Q-02-T04): the **lead routing rules** (type / province →
recipients). Leads themselves are read in the platform console (Console → Leads, Q-02-T08), not
here. Every screen asks ``access.can_manage`` (``platform.leads.manage``: Platform owner roles),
never Django model permissions; each saved or deleted rule is written to the audit log.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.contrib import admin
from django.http import HttpRequest

from .access import can_manage
from .models import LeadRoutingRule

if TYPE_CHECKING:
    _RuleAdminBase = admin.ModelAdmin[LeadRoutingRule]
else:
    _RuleAdminBase = admin.ModelAdmin


@admin.register(LeadRoutingRule)
class LeadRoutingRuleAdmin(_RuleAdminBase):
    list_display = ("name", "type", "province", "recipient_list", "active")
    list_filter = ("active", "type", "province")
    fields = ("name", "type", "province", "recipients", "active")

    @admin.display(description="recipients")
    def recipient_list(self, obj: LeadRoutingRule) -> str:
        return ", ".join(obj.recipients)

    def get_actions(self, request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
        actions = super().get_actions(request, *args, **kwargs)
        actions.pop("delete_selected", None)  # one by one, so each deletion is audited
        return actions

    def has_module_permission(self, request: HttpRequest) -> bool:
        return can_manage(request.user)

    def has_view_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return can_manage(request.user)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return can_manage(request.user)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return can_manage(request.user)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return can_manage(request.user)

    def save_model(
        self, request: HttpRequest, obj: LeadRoutingRule, form: Any, change: bool
    ) -> None:
        super().save_model(request, obj, form, change)
        _audit("leads.routing_rule.saved", obj, request.user)

    def delete_model(self, request: HttpRequest, obj: LeadRoutingRule) -> None:
        _audit("leads.routing_rule.deleted", obj, request.user)
        super().delete_model(request, obj)


def _audit(action: str, rule: LeadRoutingRule, user: Any) -> None:
    from numo9.audit.service import record

    record(
        action,
        obj=rule,
        organisation=None,
        object_label=rule.name,
        actor=user,
        meta={
            "type": rule.type,
            "province": rule.province,
            "recipients": list(rule.recipients),
            "active": rule.active,
        },
    )
