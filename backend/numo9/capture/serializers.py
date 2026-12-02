"""Request shapes of the capture API (E-05-T14)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from .models import CreatedKind


def money() -> serializers.DecimalField:
    return serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )


class NewSupplierSerializer(serializers.Serializer[Any]):
    display_name = serializers.CharField(max_length=200)
    bn = serializers.CharField(required=False, allow_blank=True, default="", max_length=9)


class ConfirmSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=CreatedKind.choices, default=CreatedKind.BILL)
    supplier = serializers.UUIDField(required=False, allow_null=True, default=None)
    create_supplier = NewSupplierSerializer(required=False, allow_null=True, default=None)
    supplier_name = serializers.CharField(required=False, allow_blank=True, default="")
    invoice_number = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    date = serializers.DateField()
    due_date = serializers.DateField(required=False, allow_null=True, default=None)
    currency = serializers.CharField(required=False, allow_blank=True, default="", max_length=3)
    subtotal = money()
    gst = money()
    hst = money()
    qst = money()
    pst = money()
    tax_total = money()
    total = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0"))
    account = serializers.UUIDField(required=False, allow_null=True, default=None)
    tax_code = serializers.UUIDField(required=False, allow_null=True, default=None)
    description = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=500
    )
    acknowledge_similar = serializers.BooleanField(required=False, default=False)


class BulkConfirmSerializer(serializers.Serializer[Any]):
    ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=100)
