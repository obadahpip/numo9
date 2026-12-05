"""Shared helpers of the remittance tests (N-07)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.tenancy.models import Organisation

BN = "123456782"
RP = f"{BN}RP0001"


def rp_account(org: Organisation, number: str = RP, **fields: Any) -> Any:
    """The organisation's RP payroll program account (A-05 tax registration)."""
    from numo9.tax.registrations import create_registration

    return create_registration(
        org, type="rp", number=number, effective_from=fields.pop("effective_from", None), **fields
    )


def profile(
    org: Organisation,
    remitter_type: str = "regular",
    effective_from: dt.date = dt.date(2026, 1, 1),
    **fields: Any,
) -> Any:
    """A remitter profile on the organisation's RP account (created when missing)."""
    from numo9.orgsettings.models import TaxRegistration
    from numo9.remittances.profiles import create_profile
    from numo9.remittances.seed import seed_rules
    from numo9.tenancy.context import org_context

    seed_rules()  # idempotent (a flushed test database loses the migration's seed)
    registration = fields.pop("registration", None)
    if registration is None:
        with org_context(org):
            registration = TaxRegistration.objects.filter(type="rp").first()
        if registration is None:
            registration = rp_account(org)
    return create_profile(
        org,
        registration=registration,
        remitter_type=remitter_type,
        effective_from=effective_from,
        **fields,
    )
