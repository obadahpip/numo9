"""Shared helpers of the EFT tests (N-06)."""

from __future__ import annotations

from typing import Any

from numo9.eft.models import EFTOriginator
from numo9.eft.originators import save_originator
from numo9.tenancy.models import Organisation

#: A complete payroll originator (an RBC-style EFT service; values are made up).
ORIGINATOR_VALUES: dict[str, Any] = {
    "name": "RBC payroll",
    "purpose": "payroll",
    "institution": "003",
    "originator_id": "MPS0012345",
    "data_centre": "00310",
    "short_name": "MAPLE PINE",
    "long_name": "Maple & Pine Supply Co.",
    "return_institution": "003",
    "return_transit": "01234",
    "return_account": "5550001",
    "transaction_code": "200",
    "is_default": True,
}


def originator(org: Organisation, user: Any = None, **values: Any) -> EFTOriginator:
    return save_originator(org, {**ORIGINATOR_VALUES, **values}, user)


def bank(org: Organisation, name: str = "Operating chequing") -> Any:
    from numo9.banking.services import create_bank_account

    return create_bank_account(org, type="chequing", display_name=name, institution="RBC")
