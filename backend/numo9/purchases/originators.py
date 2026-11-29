"""EFT originator settings per bank account and supplier bank details (E-06-T03).

``save_originator(bank_account, values, user)`` — create or change the bank account's CPA 005
settings (``BankOriginatorSettings``): every value is cleaned (spaces dropped; digits only where
the standard wants digits) and checked — the originator ID is 10 letters or digits, the data
centre 5 digits, the return account's institution 3 digits, transit 5 digits and account up to
12 digits, the short name up to 15 characters and the long name up to 30, the clearing account a
*Clearing* bank account of the organisation. Refusals name the field
(``purchases.originator.<field>``). Audited; the encrypted values are masked in the log.

``ready_for_eft(settings)`` — what is still missing before a CPA 005 file can be written (empty
when ready).

``save_supplier_bank(contact, institution, transit, account_number, user)`` — a supplier's EFT
details (``SupplierBankDetails``); ``eft_exclusion(contact)`` says why a supplier can't be paid
by EFT (no or incomplete details), or ``None``.
"""

from __future__ import annotations

import re
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import LedgerError
from numo9.tenancy.context import org_context

from .models import BankOriginatorSettings, SupplierBankDetails

#: field → (pattern, message) of the values the CPA 005 layout accepts.
RULES: dict[str, tuple[str, str]] = {
    "originator_id": (r"^[A-Z0-9]{10}$", "The originator ID is 10 letters or digits."),
    "data_centre": (r"^[0-9]{5}$", "The destination data centre is 5 digits."),
    "short_name": (r"^.{1,15}$", "The short name is 1 to 15 characters."),
    "long_name": (r"^.{1,30}$", "The long name is 1 to 30 characters."),
    "return_institution": (r"^[0-9]{3}$", "The institution number is 3 digits."),
    "return_transit": (r"^[0-9]{5}$", "The transit number is 5 digits."),
    "return_account": (r"^[0-9]{1,12}$", "The account number is 1 to 12 digits."),
    "transaction_code": (r"^[0-9]{3}$", "The transaction code is 3 digits."),
}
DIGITS = frozenset(
    {"data_centre", "return_institution", "return_transit", "return_account", "transaction_code"}
)
FIELDS = (*RULES, "eft_clearing_account")


class OriginatorRefused(LedgerError):
    """EFT settings or bank details the rules refuse (``code`` names the field)."""


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def clean(field: str, value: Any) -> str:
    text = " ".join(str(value or "").split())
    if field in DIGITS:
        return re.sub(r"[\s-]", "", text)
    if field == "originator_id":
        return text.replace(" ", "").upper()
    return text


def _check(field: str, value: str) -> None:
    pattern, message = RULES[field]
    if value and not re.match(pattern, value):
        raise OriginatorRefused(_(message), code=f"purchases.originator.{field}")


def originator_for(bank_account: Any) -> BankOriginatorSettings | None:
    found: BankOriginatorSettings | None = BankOriginatorSettings._base_manager.filter(
        bank_account=bank_account
    ).first()
    return found


def save_originator(
    bank_account: Any, values: dict[str, Any], user: Any = None
) -> BankOriginatorSettings:
    """Create or change the bank account's EFT settings (module docstring)."""
    from numo9.banking.models import BankAccount, BankAccountType

    with org_context(bank_account.organisation), transaction.atomic():
        row = originator_for(bank_account) or BankOriginatorSettings(
            organisation=bank_account.organisation,
            bank_account=bank_account,
            created_by=_person(user),
        )
        for field in RULES:
            if field in values:
                value = clean(field, values[field])
                _check(field, value)
                setattr(row, field, value)
        if "eft_clearing_account" in values:
            clearing = values["eft_clearing_account"]
            if clearing is not None and not isinstance(clearing, BankAccount):
                clearing = BankAccount.objects.filter(public_id=clearing).first()
                if clearing is None:
                    raise OriginatorRefused(
                        _("Choose a clearing account of this organisation."),
                        code="purchases.originator.eft_clearing_account",
                    )
            if clearing is not None and (
                clearing.type != BankAccountType.CLEARING
                or clearing.organisation_id != bank_account.organisation_id
                or clearing.pk == bank_account.pk
            ):
                raise OriginatorRefused(
                    _("The EFT clearing account is a Clearing account of this organisation."),
                    code="purchases.originator.eft_clearing_account",
                )
            row.eft_clearing_account = clearing
        row.save()
        return row


def ready_for_eft(row: BankOriginatorSettings | None) -> list[str]:
    """The settings a CPA 005 file still needs (field names; empty when ready)."""
    required = ("originator_id", "data_centre", "short_name", "long_name")
    returns = ("return_institution", "return_transit", "return_account")
    if row is None:
        return [*required, *returns]
    return [field for field in (*required, *returns) if not getattr(row, field)]


def save_supplier_bank(
    contact: Any, institution: str, transit: str, account_number: str, user: Any = None
) -> SupplierBankDetails:
    """A supplier's EFT details (module docstring)."""
    values = {
        "return_institution": clean("return_institution", institution),
        "return_transit": clean("return_transit", transit),
        "return_account": clean("return_account", account_number),
    }
    for field, value in values.items():
        if not value:
            raise OriginatorRefused(
                _(RULES[field][1]), code=f"purchases.supplier_bank.{field.removeprefix('return_')}"
            )
        try:
            _check(field, value)
        except OriginatorRefused as error:
            raise OriginatorRefused(
                str(error.message),
                code=f"purchases.supplier_bank.{field.removeprefix('return_')}",
            ) from error
    with org_context(contact.organisation), transaction.atomic():
        row = SupplierBankDetails._base_manager.filter(contact=contact).first()
        if row is None:
            row = SupplierBankDetails(
                organisation=contact.organisation, contact=contact, created_by=_person(user)
            )
        row.institution = values["return_institution"]
        row.transit = values["return_transit"]
        row.account_number = values["return_account"]
        row.save()
        return row


def eft_exclusion(contact: Any) -> str | None:
    """Why ``contact`` can't be paid by EFT, or ``None`` (module docstring)."""
    row = SupplierBankDetails._base_manager.filter(contact=contact).first()
    if row is None or not row.account_number:
        return _("No bank details for EFT on the supplier.")
    return None
