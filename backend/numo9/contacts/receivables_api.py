"""A customer's receivables for the mobile contact card (Y-02-T23), under
``/api/v1/o/<org>/contacts/<id>/receivables``.

``GET receivables`` ``?as_of=`` → ``{contact, as_of, currency, basis, balance, overdue, current,
buckets: [{key, label, amount}], open_documents}`` — the contact's row of the **aged receivables
summary** report (K-03-T03), computed the same way (``open_items`` → ``by_currency`` in the base
currency → ``age`` with the organisation's aging settings): ``balance`` is the row's Total,
``current`` its Current bucket and ``overdue`` the other buckets' sum. So the card's balance
owing equals the AR aging for the contact — one contact's open items instead of every customer's,
without the Reports product (the figures are the contact's own, as on its statement).

Permissions ``contacts.contacts.view``; feature ``accounting.contacts.read``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .api import READ, _one
from .models import Contact, organisation_today
from .permissions import CONTACTS_VIEW

ZERO = Decimal("0.00")


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def contact_receivables(contact: Contact, as_at: dt.date) -> dict[str, Any]:
    """The contact's aged receivables row as at ``as_at`` (module docstring)."""
    from numo9.currencies.rates import base_currency
    from numo9.reports.aging import age, buckets_from, org_aging
    from numo9.reports.fx import by_currency
    from numo9.reports.open_items import open_items

    organisation = contact.organisation
    edges, basis = org_aging(organisation)
    buckets = buckets_from(edges)
    currency = base_currency(organisation)
    items = by_currency(open_items(organisation, "receivables", as_at, [contact.pk]), "", currency)
    aging = age(items, as_at, basis, buckets)
    row = aging.rows.get(contact.pk)
    amounts = {b.key: (row.amounts.get(b.key, ZERO) if row else ZERO) for b in buckets}
    current_key = buckets[0].key
    balance = sum(amounts.values(), ZERO)
    current = amounts[current_key]
    return {
        "contact": {"id": str(contact.public_id), "name": contact.display_name},
        "as_of": as_at.isoformat(),
        "currency": currency,
        "basis": basis,
        "balance": _money(balance),
        "current": _money(current),
        "overdue": _money(balance - current),
        "buckets": [
            {"key": b.key, "label": str(b.label), "amount": _money(amounts[b.key])} for b in buckets
        ],
        "open_documents": len(row.items) if row else 0,
    }


class ContactReceivablesView(APIView):
    queryset = Contact._base_manager.none()

    @requires_permission(CONTACTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="contacts_receivables",
        summary="A customer's balance owing and overdue (the AR aging row)",
        parameters=[OpenApiParameter("as_of", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        contact = _one(public_id)
        raw = request.query_params.get("as_of")
        if raw:
            try:
                as_at = dt.date.fromisoformat(raw)
            except ValueError:
                raise ValidationError({"as_of": [_("Use a date like 2026-03-31.")]}) from None
        else:
            as_at = organisation_today(current_org())
        return Response(contact_receivables(contact, as_at))
