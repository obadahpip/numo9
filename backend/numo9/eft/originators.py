"""EFT originator settings (N-06-T02): create, change, archive; masked views.

- ``save_originator(organisation, values, user, originator=None)`` — create (``originator`` None)
  or change an ``EFTOriginator``. Values are cleaned first (spaces and dashes dropped from the
  digit fields, the originator ID upper-cased without spaces) then checked by the model
  (``eft.originator.<field>`` codes). ``is_default`` moves the default of the purpose to this
  originator. Audited by AuditedModel (encrypted values masked).
- ``archive(originator, user)`` — soft delete (files already made keep pointing at it).
- ``default_for(organisation, purpose)`` / ``active_for(organisation, purpose)``.
- ``masked(originator)`` — what screens and APIs show: never the originator ID or the return
  account in clear (``•••• 5678``).
- ``plain(originator)`` — the clear values, for the builder only (``numo9.eft.service``). Never log
  or serialise its result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import EFTError, EFTOriginator, OriginatorPurpose

DIGIT_FIELDS = frozenset(
    {
        "institution",
        "data_centre",
        "return_institution",
        "return_transit",
        "return_account",
        "transaction_code",
    }
)
TEXT_FIELDS = frozenset({"name", "short_name", "long_name"})
CHOICE_FIELDS = frozenset({"purpose", "currency", "record_separator", "unused_segment_fill"})
FLAG_FIELDS = frozenset({"uppercase", "active", "is_default"})
EDITABLE = DIGIT_FIELDS | TEXT_FIELDS | CHOICE_FIELDS | FLAG_FIELDS | {"originator_id"}


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def clean(field: str, value: Any) -> Any:
    if field in FLAG_FIELDS:
        return bool(value)
    text = " ".join(str(value if value is not None else "").split())
    if field in DIGIT_FIELDS:
        return re.sub(r"[\s-]", "", text)
    if field == "originator_id":
        return text.replace(" ", "").upper()
    if field in CHOICE_FIELDS:
        return text
    return text


def _bank_account(organisation: Any, value: Any) -> Any:
    from numo9.banking.models import BankAccount

    if value in (None, ""):
        return None
    if isinstance(value, BankAccount):
        found = value if value.organisation_id == organisation.pk else None
    else:
        found = BankAccount.objects.filter(public_id=value).first()
    if found is None:
        raise EFTError.on(
            "bank_account",
            _("Choose a bank account of this organisation."),
            "eft.originator.bank_account",
        )
    return found


def save_originator(
    organisation: Any,
    values: dict[str, Any],
    user: Any = None,
    originator: EFTOriginator | None = None,
) -> EFTOriginator:
    """Create or change an originator (module docstring)."""
    with org_context(organisation), transaction.atomic():
        row = originator or EFTOriginator(organisation=organisation, created_by=_person(user))
        for field in EDITABLE:
            if field in values:
                setattr(row, field, clean(field, values[field]))
        if "bank_account" in values:
            row.bank_account = _bank_account(organisation, values["bank_account"])
        if row.is_default and row.active:
            others = EFTOriginator.objects.filter(
                purpose=row.purpose, is_default=True, deleted_at__isnull=True
            )
            if row.pk is not None:
                others = others.exclude(pk=row.pk)
            for other in others:
                other.is_default = False
                other.save(update_fields=["is_default", "updated_at"])
        elif not row.active:
            row.is_default = False
        try:
            row.full_clean(exclude=["created_by"])
        except ValidationError as error:
            raise _own_codes(error) from None
        row.save()
        return row


def _own_codes(error: ValidationError) -> ValidationError:
    """Keep only the ``eft.originator.*`` message of a field that has one (Django's generic
    "This field cannot be blank." says less than ours)."""
    cleaned: dict[str, list[ValidationError]] = {}
    for field, errors in error.error_dict.items():
        own = [e for e in errors if str(e.code or "").startswith("eft.")]
        cleaned[field] = own or list(errors)
    return ValidationError(cleaned)


def archive(originator: EFTOriginator, user: Any = None) -> EFTOriginator:
    with org_context(originator.organisation), transaction.atomic():
        originator.active = False
        originator.is_default = False
        originator.save(update_fields=["active", "is_default", "updated_at"])
        originator.soft_delete()
        return originator


def active_for(organisation: Any, purpose: str = OriginatorPurpose.PAYROLL) -> list[EFTOriginator]:
    with org_context(organisation):
        return list(
            EFTOriginator.objects.filter(purpose=purpose, active=True, deleted_at__isnull=True)
            .select_related("bank_account")
            .order_by("-is_default", "name")
        )


def default_for(
    organisation: Any, purpose: str = OriginatorPurpose.PAYROLL
) -> EFTOriginator | None:
    found = active_for(organisation, purpose)
    return found[0] if found else None


def masked(row: EFTOriginator) -> dict[str, Any]:
    """The originator as screens and APIs show it (never a value in clear)."""
    account = row.bank_account
    return {
        "id": str(row.public_id),
        "name": row.name,
        "purpose": row.purpose,
        "bank_account": (
            {"id": str(account.public_id), "name": account.display_name} if account else None
        ),
        "institution": row.institution,
        "originator_id": row.originator_masked,
        "data_centre": row.data_centre,
        "short_name": row.short_name,
        "long_name": row.long_name,
        "return_institution": row.return_institution,
        "return_transit": row.return_transit,
        "return_account": row.return_account_masked,
        "transaction_code": row.transaction_code,
        "currency": row.currency,
        "record_separator": row.record_separator,
        "unused_segment_fill": row.unused_segment_fill,
        "uppercase": row.uppercase,
        "active": row.active,
        "is_default": row.is_default,
    }


@dataclass(frozen=True)
class PlainOriginator:
    """The clear settings the builder needs (module docstring: never log or serialise)."""

    originator_id: str
    data_centre: str
    short_name: str
    long_name: str
    return_institution: str
    return_transit: str
    return_account: str
    transaction_code: str
    currency: str
    record_separator: str
    unused_segment_fill: str
    uppercase: bool


def plain(row: EFTOriginator) -> PlainOriginator:
    return PlainOriginator(
        originator_id=row.originator_id or "",
        data_centre=row.data_centre,
        short_name=row.short_name,
        long_name=row.long_name,
        return_institution=row.return_institution,
        return_transit=row.return_transit,
        return_account=row.return_account or "",
        transaction_code=row.transaction_code,
        currency=row.currency,
        record_separator=row.record_separator,
        unused_segment_fill=row.unused_segment_fill,
        uppercase=row.uppercase,
    )
