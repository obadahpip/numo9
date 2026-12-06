"""Shared helpers of the remittance tests (N-07)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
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


def posted_run(
    org: Organisation,
    team: dict[str, Any],
    lines: Sequence[tuple[Any, Sequence[tuple[str, str, str]]]],
    **fields: Any,
) -> Any:
    """An off-cycle (bonus by default) run with ``lines`` = [(worker, [(kind, code, amount)])],
    calculated and submitted by Dana, approved by Omar and posted (N-02 services)."""
    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.posting import post
    from numo9.payroll.runs import calculate
    from tests.payroll_run_helpers import line, run

    values: dict[str, Any] = {"run_type": "bonus", **fields}
    day = values.setdefault("pay_date", dt.date(2026, 12, 18))
    values.setdefault("period_start", day)
    values.setdefault("period_end", day)
    pay_run = run(org, values.pop("sched", None), **values)
    for worker, items in lines:
        line(pay_run, worker, items)
    pay_run = calculate(pay_run, team["dana"])
    pay_run = submit_for_approval(pay_run, team["dana"])
    pay_run = approve(pay_run, team["omar"])
    return post(pay_run, team["dana"]).run


def hsf_type(org: Organisation, rate: str = "0.0165", **fields: Any) -> Any:
    """The Québec Health Services Fund as the organisation's N-03 employer contribution type
    (code ``hsf``, formula ``eht``) with a QC rate from 1 January 2026 (N-07-T06)."""
    from decimal import Decimal

    from numo9.payroll.item_seed import ensure_system_item_types
    from numo9.payroll.models import EmployerContributionRate, PayItemType
    from numo9.tenancy.context import org_context

    ensure_system_item_types(org)
    with org_context(org):
        kind = PayItemType(
            organisation=org,
            code="hsf",
            name="Health Services Fund (Québec)",
            category="employer_contribution",
            calc_method="formula",
            formula="eht",
            not_reported=True,
        )
        kind.full_clean()
        kind.save()
        row = EmployerContributionRate(
            organisation=org,
            item_type=kind,
            jurisdiction="QC",
            rate=Decimal(rate),
            annual_exemption=Decimal(fields.pop("annual_exemption", "0")),
            effective_from=fields.pop("effective_from", dt.date(2026, 1, 1)),
            **fields,
        )
        row.full_clean()
        row.save()
        return kind
