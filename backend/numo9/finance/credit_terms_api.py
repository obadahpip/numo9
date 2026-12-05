"""Credit-terms accounts API (FN-04-T11, wireframe FN-04.4 markers 7–9) — the account mapping
of the Finance settings: ``GET`` / ``PATCH /api/v1/o/<org>/finance/credit-terms/accounts``.

``GET`` → per role (discount received, discount allowed, interest income, interest expense,
penalties): the mapped account (or null), the chart's default the postings use when nothing is
mapped, and the accounts the role accepts (``credit_accounts.account_problem``: active, postable,
not a control account, of the role's type); plus the last change (who, when) from the audit log.
``PATCH {"interest_income": "<account id>" | null, …}`` maps the roles given (null = back to the
default); a refused account is a 400 with the role as the field and the reason, nothing saved.

Permissions ``finance.credit_terms.view`` / ``.manage``; feature ``finance.credit_terms.read`` /
``.write`` (the Finance product: without it, 402).

FN-04-T12 adds, on the same permissions and feature keys (under ``/api/v1/o/<org>/finance/``):

- ``GET terms-interest/runs/preview?as_at=&contact=`` — the interest run preview (FN-04-T07):
  charges per customer and currency with their lines, the skipped invoices with the reason;
- ``POST terms-interest/runs`` ``{as_at, expected_total, tax_code, account, contact, drafts}`` —
  creates the interest-charge invoices (201); a stale total or a refused account is a 409
  ``{code, detail}``;
- ``GET terms-interest/charged?date_from=&date_to=`` — interest charged per customer, GL tie-out;
- ``GET discounts/analytics?side=&group_by=&date_from=&date_to=`` — discounts captured vs missed
  (FN-04-T10);
- ``GET credit-terms/export?tab=&export=csv|xlsx&…`` — a tab of the screen as a file;
- ``GET bills/<id>/cost-of-forgoing?pay_on=`` — the bill's pay now or later figures (FN-04-T05);
- ``GET invoices/<id>/interest-accrued?as_at=`` — the interest an overdue invoice has accrued
  and not yet charged (the invoice chip, FN-04-T14);
- ``GET supplier-interest?date_from=&date_to=`` — supplier interest per supplier, the records and
  the GL tie-out; ``POST supplier-interest/from-statement`` ``{line, non_deductible, drafts}``;
  ``GET supplier-interest/accrual/preview?as_at=&contact=`` and ``POST supplier-interest/accrual``
  ``{as_at, contact, non_deductible, drafts, expected_total}`` (FN-04-T08).

The bill and invoice endpoints live under the finance prefix (not ``/bills/…``) so the Finance
feature key and permissions guard them like the rest of FN-04.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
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


# ---- FN-04-T12: interest run, analytics, cost of forgoing, supplier interest -------------------


def _date(params: Any, name: str) -> dt.date | None:
    text = params.get(name)
    if not text:
        return None
    try:
        return dt.date.fromisoformat(str(text))
    except ValueError:
        raise ValidationError({name: [_("Enter a date as YYYY-MM-DD.")]}) from None


def _today(organisation: Any) -> dt.date:
    from django.utils import timezone

    from numo9.orgsettings.locks import local_date

    return local_date(organisation, timezone.now())


def _period(request: Request, organisation: Any) -> tuple[dt.date, dt.date]:
    """``date_from`` / ``date_to`` (default: the current calendar quarter to date)."""
    today = _today(organisation)
    start = _date(request.query_params, "date_from")
    end = _date(request.query_params, "date_to")
    if start is None:
        start = dt.date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
    if end is None:
        end = today
    if end < start:
        raise ValidationError({"date_to": [_("The end date can't be before the start date.")]})
    return start, end


def _contact(value: Any) -> Any:
    """The organisation's contact with this id (400 when unknown); ``None`` when not given."""
    from numo9.contacts.models import Contact

    if value in (None, ""):
        return None
    found = Contact.objects.filter(public_id=_uuid(value)).first()
    if found is None:
        raise ValidationError(
            {"contact": [_("There's no contact with this id in this organisation.")]}
        )
    return found


def _refused(error: DjangoValidationError) -> Response:
    """409 ``{code, detail}`` for a refused credit-terms action."""
    return Response(
        {
            "code": getattr(error, "code", None) or "finance.credit_terms.refused",
            "detail": error.messages[0],
        },
        status=status.HTTP_409_CONFLICT,
    )


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _calc_json(found: Any) -> dict[str, Any] | None:
    if found is None:
        return None
    return {
        "start": found.start.isoformat(),
        "end": found.end.isoformat(),
        "days": found.days,
        "balance": _money(found.balance),
        "amount": _money(found.amount),
        "minimum_applied": found.amount > found.exact.quantize(Decimal("0.01")),
    }


def _terms_json(terms: Any) -> dict[str, Any] | None:
    if terms is None:
        return None
    return {
        "rate_pct": f"{terms.rate_pct.normalize():f}",
        "period": terms.period,
        "method": terms.method,
        "grace_days": terms.grace_days,
        "minimum": _money(terms.minimum),
        "annual_pct": f"{terms.annual_pct.normalize():f}",
    }


def overdue_json(line: Any) -> dict[str, Any]:
    return {
        "invoice": {"id": line.public_id, "number": line.number},
        "currency": line.currency,
        "due_date": line.due_date.isoformat() if line.due_date else None,
        "balance": _money(line.balance),
        "terms": _terms_json(line.terms),
        "calculation": _calc_json(line.calculation),
        "amount": _money(line.amount),
        "skipped": line.skipped,
    }


def preview_json(found: Any) -> dict[str, Any]:
    from numo9.contacts.models import Contact

    names = dict(
        Contact._base_manager.filter(
            pk__in={c.contact_id for c in found.charges} | {s.contact_id for s in found.skipped}
        ).values_list("pk", "public_id")
    )
    labels = dict(
        Contact._base_manager.filter(pk__in={s.contact_id for s in found.skipped}).values_list(
            "pk", "display_name"
        )
    )
    return {
        "as_at": found.as_at.isoformat(),
        "account": _ref(found.account),
        "tax_code": found.tax_code,
        "total": _money(found.total),
        "charges": [
            {
                "contact": {"id": str(names.get(c.contact_id, "")), "name": c.contact_name},
                "currency": c.currency,
                "total": _money(c.total),
                "lines": [overdue_json(line) for line in c.lines],
            }
            for c in found.charges
        ],
        "skipped": [
            {
                **overdue_json(line),
                "contact": {
                    "id": str(names.get(line.contact_id, "")),
                    "name": str(labels.get(line.contact_id, "")),
                },
            }
            for line in found.skipped
        ],
    }


class InterestRunPreviewView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_interest_run_preview",
        summary="Preview a late-interest run: charges per customer and currency, skipped invoices",
        parameters=[
            OpenApiParameter("as_at", OpenApiTypes.DATE),
            OpenApiParameter("contact", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .interest_run import preview

        organisation = current_org()
        with org_context(organisation):
            as_at = _date(request.query_params, "as_at") or _today(organisation)
            contact = _contact(request.query_params.get("contact"))
            return Response(preview_json(preview(organisation, as_at, contact=contact)))


class InterestRunSerializer(serializers.Serializer[Any]):
    as_at = serializers.DateField()
    expected_total = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)
    tax_code = serializers.CharField(required=False, allow_blank=True, max_length=80)
    account = serializers.UUIDField(required=False, allow_null=True)
    contact = serializers.UUIDField(required=False, allow_null=True)
    drafts = serializers.BooleanField(required=False, default=False)


class InterestRunsView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_interest_run_commit",
        summary="Create the interest-charge invoices of a run (recalculated; stale total refused)",
        request=InterestRunSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.ledger.models import Account
        from numo9.sales.invoices_api import invoice_url

        from .interest_run import DEFAULT_TAX_CODE, commit

        organisation = current_org()
        given = InterestRunSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        with org_context(organisation):
            account = None
            if data.get("account"):
                account = Account.objects.filter(public_id=data["account"]).first()
                if account is None:
                    raise ValidationError(
                        {"account": [_("There's no account with this id in this organisation.")]}
                    )
            contact = _contact(data.get("contact"))
            try:
                result = commit(
                    organisation,
                    data["as_at"],
                    request.user,
                    contact=contact,
                    expected_total=data.get("expected_total"),
                    tax_code=data.get("tax_code") or DEFAULT_TAX_CODE,
                    account=account,
                    drafts=data["drafts"],
                )
            except DjangoValidationError as error:
                return _refused(error)
            return Response(
                {
                    "as_at": result.as_at.isoformat(),
                    "total": _money(result.total),
                    "invoices": [
                        {
                            "id": str(i.public_id),
                            "number": i.number,
                            "status": i.status,
                            "contact": i.contact.display_name,
                            "currency": i.currency,
                            "total": _money(Decimal(i.total)),
                            "url": invoice_url(i),
                        }
                        for i in result.invoices
                    ],
                },
                status=status.HTTP_201_CREATED,
            )


class InterestChargedView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_interest_charged",
        summary="Late interest charged to customers in a period, per customer, with the GL tie-out",
        parameters=[
            OpenApiParameter("date_from", OpenApiTypes.DATE),
            OpenApiParameter("date_to", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .interest_analytics import interest_charged

        organisation = current_org()
        start, end = _period(request, organisation)
        return Response(interest_charged(organisation, start, end).as_dict())


def _analytics_args(request: Request) -> tuple[str, str]:
    from .discount_analytics import BY_CONTACT, BY_MONTH, PURCHASE, SALES

    side = request.query_params.get("side", PURCHASE)
    group_by = request.query_params.get("group_by", BY_CONTACT)
    if side not in (PURCHASE, SALES):
        raise ValidationError({"side": [_("Use purchase or sales.")]})
    if group_by not in (BY_CONTACT, BY_MONTH):
        raise ValidationError({"group_by": [_("Use contact or month.")]})
    return side, group_by


class DiscountAnalyticsView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_discount_analytics",
        summary="Early-payment discounts captured vs missed, by contact or month, GL tie-out",
        parameters=[
            OpenApiParameter("side", OpenApiTypes.STR, enum=["purchase", "sales"]),
            OpenApiParameter("group_by", OpenApiTypes.STR, enum=["contact", "month"]),
            OpenApiParameter("date_from", OpenApiTypes.DATE),
            OpenApiParameter("date_to", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .discount_analytics import discount_analytics

        organisation = current_org()
        side, group_by = _analytics_args(request)
        start, end = _period(request, organisation)
        found = discount_analytics(
            organisation, side, start, end, group_by=group_by, today=_today(organisation)
        )
        return Response(found.as_dict())


class CreditTermsExportView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_credit_terms_export",
        summary="A tab of the Credit terms & interest screen as CSV or XLSX",
        parameters=[
            OpenApiParameter(
                "tab", OpenApiTypes.STR, enum=["captured", "missed", "charged", "received"]
            ),
            OpenApiParameter("export", OpenApiTypes.STR, enum=["csv", "xlsx"]),
            OpenApiParameter("side", OpenApiTypes.STR, enum=["purchase", "sales"]),
            OpenApiParameter("group_by", OpenApiTypes.STR, enum=["contact", "month"]),
            OpenApiParameter("date_from", OpenApiTypes.DATE),
            OpenApiParameter("date_to", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> HttpResponse:
        from .credit_terms_export import FORMATS, TABS, export
        from .discount_analytics import discount_analytics
        from .interest_analytics import interest_charged, interest_received

        organisation = current_org()
        tab = request.query_params.get("tab", "captured")
        fmt = request.query_params.get("export", "csv")
        if tab not in TABS:
            raise ValidationError({"tab": [_("Use captured, missed, charged or received.")]})
        if fmt not in FORMATS:
            raise ValidationError({"export": [_("Use csv or xlsx.")]})
        start, end = _period(request, organisation)
        if tab == "charged":
            payload = interest_charged(organisation, start, end).as_dict()
        elif tab == "received":
            payload = interest_received(organisation, start, end).as_dict()
        else:
            side, group_by = _analytics_args(request)
            payload = discount_analytics(
                organisation, side, start, end, group_by=group_by, today=_today(organisation)
            ).as_dict()
        locale = (getattr(request, "LANGUAGE_CODE", None) or "en-ca").lower()
        body, content_type, name = export(tab, payload, fmt, locale)
        response = HttpResponse(body, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class BillCostOfForgoingView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_bill_cost_of_forgoing",
        summary="A bill's pay now or later figures and the cost of forgoing the discount",
        parameters=[OpenApiParameter("pay_on", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.purchases.models import Bill

        from .cost_of_forgoing import for_bill

        organisation = current_org()
        with org_context(organisation):
            bill = (
                Bill.objects.filter(public_id=public_id, deleted_at__isnull=True)
                .select_related("terms")
                .first()
            )
            if bill is None:
                raise NotFound
            pay_on = _date(request.query_params, "pay_on")
            found = for_bill(bill, today=_today(organisation), pay_on=pay_on)
            return Response({"bill": {"id": str(bill.public_id)}, **found.as_dict()})


class InvoiceInterestAccruedView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_invoice_interest_accrued",
        summary="Late interest an overdue invoice has accrued and not yet charged",
        parameters=[OpenApiParameter("as_at", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.sales.models import Invoice

        from .credit_interest import overdue_interest

        organisation = current_org()
        with org_context(organisation):
            invoice = Invoice.objects.filter(public_id=public_id).select_related("contact").first()
            if invoice is None:
                raise NotFound
            as_at = _date(request.query_params, "as_at") or _today(organisation)
            lines = overdue_interest(
                organisation, as_at, contact=invoice.contact, include_skipped=True
            )
            mine = next((line for line in lines if line.invoice_id == invoice.pk), None)
            body: dict[str, Any] = {
                "invoice": {"id": str(invoice.public_id)},
                "as_at": as_at.isoformat(),
                "overdue": mine is not None,
                "accrued": _money(mine.amount) if mine else "0.00",
                "currency": invoice.currency,
            }
            if mine is not None:
                body.update(overdue_json(mine))
            return Response(body)


def supplier_interest_json(row: Any) -> dict[str, Any]:
    from numo9.purchases.api import bill_url

    return {
        "id": str(row.public_id),
        "supplier": {"id": str(row.contact.public_id), "name": row.contact.display_name},
        "source": row.source,
        "date": row.date.isoformat(),
        "currency": row.currency,
        "amount": _money(Decimal(row.amount)),
        "non_deductible": row.non_deductible,
        "bill": {
            "id": str(row.bill.public_id),
            "number": row.bill.number,
            "status": row.bill.status,
            "url": bill_url(row.bill),
        },
        "start": row.start.isoformat() if row.start else None,
        "end": row.end.isoformat() if row.end else None,
        "days": row.days,
    }


def accrual_json(charges: list[Any]) -> dict[str, Any]:
    from numo9.contacts.models import Contact

    contacts = {
        c.pk: c
        for c in Contact._base_manager.filter(pk__in={charge.contact_id for charge in charges})
    }
    total = sum((charge.total for charge in charges), Decimal("0.00"))
    return {
        "total": _money(total),
        "charges": [
            {
                "supplier": {
                    "id": str(contacts[c.contact_id].public_id),
                    "name": contacts[c.contact_id].display_name,
                },
                "currency": c.currency,
                "total": _money(c.total),
                "lines": [
                    {
                        "bill": line.number,
                        "terms": _terms_json(line.terms),
                        "calculation": _calc_json(line.calculation),
                        "amount": _money(line.amount),
                    }
                    for line in c.lines
                ],
            }
            for c in charges
        ],
    }


class SupplierInterestView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_supplier_interest",
        summary="Supplier interest recorded in a period: per supplier, records, GL tie-out",
        parameters=[
            OpenApiParameter("date_from", OpenApiTypes.DATE),
            OpenApiParameter("date_to", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .interest_analytics import interest_received
        from .models import SupplierInterest

        organisation = current_org()
        start, end = _period(request, organisation)
        body = interest_received(organisation, start, end).as_dict()
        with org_context(organisation):
            rows = (
                SupplierInterest.objects.filter(date__gte=start, date__lte=end)
                .select_related("contact", "bill")
                .order_by("-date", "-pk")[:500]
            )
            body["records"] = [supplier_interest_json(row) for row in rows]
        return Response(body)


class StatementInterestSerializer(serializers.Serializer[Any]):
    line = serializers.UUIDField()
    non_deductible = serializers.BooleanField(required=False, default=False)
    drafts = serializers.BooleanField(required=False, default=False)


class SupplierInterestFromStatementView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_supplier_interest_from_statement",
        summary="Record a supplier statement interest line as an interest bill (Dr expense, Cr AP)",
        request=StatementInterestSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import SupplierStatementLine

        from .supplier_interest import record_from_statement

        organisation = current_org()
        given = StatementInterestSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        with org_context(organisation):
            line = (
                SupplierStatementLine.objects.filter(public_id=data["line"])
                .select_related("statement__contact")
                .first()
            )
            if line is None:
                raise ValidationError(
                    {"line": [_("There's no statement line with this id in this organisation.")]}
                )
            try:
                record = record_from_statement(
                    line,
                    request.user,
                    non_deductible=data["non_deductible"],
                    drafts=data["drafts"],
                )
            except DjangoValidationError as error:
                return _refused(error)
            return Response(supplier_interest_json(record), status=status.HTTP_201_CREATED)


class SupplierAccrualPreviewView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="finance_supplier_interest_accrual_preview",
        summary="Preview supplier interest accrued per the suppliers' terms (writes nothing)",
        parameters=[
            OpenApiParameter("as_at", OpenApiTypes.DATE),
            OpenApiParameter("contact", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .supplier_interest import preview_accrual

        organisation = current_org()
        with org_context(organisation):
            as_at = _date(request.query_params, "as_at") or _today(organisation)
            contact = _contact(request.query_params.get("contact"))
            body = accrual_json(preview_accrual(organisation, as_at, contact=contact))
            return Response({"as_at": as_at.isoformat(), **body})


class AccrualSerializer(serializers.Serializer[Any]):
    as_at = serializers.DateField()
    contact = serializers.UUIDField(required=False, allow_null=True)
    non_deductible = serializers.BooleanField(required=False, default=False)
    drafts = serializers.BooleanField(required=False, default=False)
    expected_total = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)


class SupplierAccrualView(APIView):
    queryset = FinanceSettings._base_manager.none()

    @requires_permission(CREDIT_TERMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="finance_supplier_interest_accrue",
        summary="Accrue supplier interest per terms: one bill per supplier and currency",
        request=AccrualSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from django.db import transaction

        from .credit_accounts import CreditTermsRefused
        from .supplier_interest import accrue

        organisation = current_org()
        given = AccrualSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        with org_context(organisation):
            contact = _contact(data.get("contact"))
            try:
                with transaction.atomic():
                    made = accrue(
                        organisation,
                        data["as_at"],
                        request.user,
                        contact=contact,
                        non_deductible=data["non_deductible"],
                        drafts=data["drafts"],
                    )
                    total = sum((Decimal(r.amount) for r in made), Decimal("0.00"))
                    expected = data.get("expected_total")
                    if expected is not None and Decimal(expected) != total:
                        raise CreditTermsRefused(
                            _(
                                "The interest changed since the preview (%(expected)s, now "
                                "%(total)s): preview the accrual again."
                            ),
                            code="finance.supplier_interest.stale",
                            params={"expected": f"{expected:.2f}", "total": f"{total:.2f}"},
                        )
            except DjangoValidationError as error:
                return _refused(error)
            return Response(
                {
                    "as_at": data["as_at"].isoformat(),
                    "total": _money(total),
                    "records": [supplier_interest_json(r) for r in made],
                },
                status=status.HTTP_201_CREATED,
            )
