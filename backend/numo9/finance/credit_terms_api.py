"""Credit-terms accounts API (FN-04-T11, wireframe FN-04.4 markers 7–9) — the account mapping
of the Finance settings: ``GET`` / ``PATCH /api/v1/o/<org>/finance/credit-terms/accounts``.

``GET`` → per role (discount received, discount allowed, interest income, interest expense,
penalties): the mapped account (or null), the chart's default the postings use when nothing is
mapped, and the accounts the role accepts (``credit_accounts.account_problem``: active, postable,
not a control account, of the role's type); plus the last change (who, when) from the audit log.
``PATCH {"interest_income": "<account id>" | null, …}`` maps the roles given (null = back to the
default); a refused account is a 400 with the role as the field and the reason, nothing saved.

Permissions ``finance.credit_terms.view`` / ``.manage``; feature ``finance.credit_terms.read`` /
``.write`` (the Finance product: without it, 402). FN-04-T12 adds the run, analytics and
supplier-interest endpoints on the same key.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org, org_context

from .credit_accounts import (
    FIELDS,
    ROLES,
    account_problem,
    default_account,
    mapped_account,
    mapping_errors,
    role_label,
    save_mapping,
)
from .models import FinanceSettings
from .permissions import CREDIT_TERMS_MANAGE, CREDIT_TERMS_VIEW

READ = "finance.credit_terms.read"
WRITE = "finance.credit_terms.write"


def _ref(account: Any) -> dict[str, Any] | None:
    if account is None:
        return None
    return {"id": str(account.public_id), "code": account.code, "name": account.name}


def _last_change(organisation: Any) -> dict[str, Any] | None:
    from numo9.audit.models import AuditEvent
    from numo9.audit.service import object_id_of

    found = _settings_row(organisation)
    if found is None:
        return None
    fields = set(FIELDS.values())
    events = AuditEvent.objects.filter(
        object_type="finance.FinanceSettings", object_id=object_id_of(found)
    ).order_by("-created_at")
    for event in events[:50]:
        if fields & set((event.changes or {}).keys()):
            return {"at": event.created_at.isoformat(), "by": event.actor_label}
    return None


def _settings_row(organisation: Any) -> Any:
    return FinanceSettings.objects.filter(deleted_at__isnull=True).first()


def accounts_json(organisation: Any) -> dict[str, Any]:
    from numo9.ledger.models import Account, AccountStatus

    with org_context(organisation):
        candidates = list(
            Account.objects.filter(status=AccountStatus.ACTIVE, deleted_at__isnull=True)
            .exclude(is_bank=True)
            .order_by("code")
        )
        parents = set(
            Account.objects.filter(parent__isnull=False, deleted_at__isnull=True).values_list(
                "parent_id", flat=True
            )
        )
        rows = []
        for role in ROLES:
            rows.append(
                {
                    "role": role,
                    "label": str(role_label(role)),
                    "account": _ref(mapped_account(organisation, role)),
                    "default": _ref(default_account(organisation, role)),
                    "choices": [
                        _ref(a)
                        for a in candidates
                        if account_problem(organisation, role, a, parent=a.pk in parents) is None
                    ],
                }
            )
        return {"accounts": rows, "last_change": _last_change(organisation)}


class CreditTermsAccountsView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_credit_terms_accounts",
        summary="The credit-terms accounts: mapped, default and allowed accounts per role",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(accounts_json(current_org()))

    @requires_permission(CREDIT_TERMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_credit_terms_accounts_update",
        summary="Map accounts to the credit-terms roles (null = the chart's default)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any) -> Response:
        from numo9.ledger.models import Account

        organisation = current_org()
        data = request.data if isinstance(request.data, dict) else {}
        changes: dict[str, Any] = {}
        errors: dict[str, list[str]] = {}
        with org_context(organisation):
            for role, value in data.items():
                if role not in ROLES:
                    errors[role] = [_("Unknown account role.")]
                    continue
                if value in (None, ""):
                    changes[role] = None
                    continue
                account = Account.objects.filter(public_id=_uuid(value)).first()
                if account is None:
                    errors[role] = [_("There's no account with this id in this organisation.")]
                    continue
                changes[role] = account
            for role, why in mapping_errors(organisation, changes).items():
                errors.setdefault(role, []).append(why)
        if not errors:
            try:
                save_mapping(organisation, changes, request.user)
            except DjangoValidationError as error:  # changed in between: refused as a whole
                errors = {k: [str(m) for m in v] for k, v in error.message_dict.items()}
        if errors:
            return Response(
                {"code": "finance.credit_terms.invalid_account", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(accounts_json(organisation))


def _uuid(value: Any) -> Any:
    import uuid

    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None
