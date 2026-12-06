"""``GET /tracking`` — tracking categories and their options (W-01-T12).

Journal lines carry tracking as ``{category: option}`` (C-01 / C-03). The categories are not a
separate table: they are what the organisation uses — the categories and options found on its
journal lines (with how many lines use each) — plus the options People offers for the
``department`` category (M-02-T07), even before a line uses them.
"""

from __future__ import annotations

from typing import Any

from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import JournalLine
from numo9.rbac.drf import requires_permission

from ..drf import requires_scope
from ..views import PublicAPIView


class OptionSerializer(serializers.Serializer[Any]):
    value = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]  # the option's label
    lines = serializers.IntegerField(help_text="Journal lines using the option")


class CategorySerializer(serializers.Serializer[Any]):
    category = serializers.CharField()
    options = OptionSerializer(many=True)


class TrackingSerializer(serializers.Serializer[Any]):
    data = CategorySerializer(many=True)  # type: ignore[assignment]  # the body's data key


def _in_use(organisation: Any) -> dict[str, dict[str, int]]:
    table = JournalLine._meta.db_table
    sql = (
        f"SELECT t.key, t.value, count(*) FROM {connection.ops.quote_name(table)} l, "  # noqa: S608 — table name from the model
        "jsonb_each_text(l.tracking) t WHERE l.organisation_id = %s "
        "AND l.tracking <> '{}'::jsonb GROUP BY 1, 2 ORDER BY 1, 2"
    )
    found: dict[str, dict[str, int]] = {}
    with connection.cursor() as cursor:
        cursor.execute(sql, [organisation.pk])
        for category, value, count in cursor.fetchall():
            found.setdefault(str(category), {})[str(value)] = int(count)
    return found


def tracking_body(organisation: Any) -> dict[str, Any]:
    used = _in_use(organisation)
    labels: dict[tuple[str, str], str] = {}
    from numo9.people.tracking import tracking_options

    for option in tracking_options():
        labels[(option["category"], option["value"])] = option["label"]
        used.setdefault(option["category"], {}).setdefault(option["value"], 0)
    return {
        "data": [
            {
                "category": category,
                "options": [
                    {"value": value, "label": labels.get((category, value), value), "lines": n}
                    for value, n in sorted(options.items())
                ],
            }
            for category, options in sorted(used.items())
        ]
    }


class TrackingView(PublicAPIView):
    @requires_permission("accounting.journals.view")
    @requires_feature("accounting.journals.read")
    @requires_scope("accounting:read")
    @extend_schema(
        operation_id="tracking_list",
        summary="Tracking categories and options in use",
        responses={200: TrackingSerializer},
        tags=["Accounting"],
    )
    def get(self, request: Request) -> Response:
        return Response(tracking_body(self.require_principal().organisation))
