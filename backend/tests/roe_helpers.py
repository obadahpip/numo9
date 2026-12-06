"""Shared fixtures of the ROE tests (N-09-T05 …): an organisation ready for ROEs (legal name,
mailing address, RP account), a worker with SIN and address, and a complete bi-weekly ROE
(Maya Chen laid off — shortage of work —, last day paid Fri 13 Nov 2026, final pay period ending
Fri 20 Nov 2026) whose 15C pay periods are filled by hand, as the auto-fill (N-09-T03) will."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.orgsettings.models import OrganisationSettings
from numo9.orgsettings.service import get_settings
from numo9.people import pii
from numo9.roe.models import ROE, ROEPayment, ROEPayPeriodEarning, ROEReasonCode
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import SIN_A, worker

D = dt.date
RP = "123456782RP0001"
PERIOD = Decimal("2000.00")


def roe_org(name: str = "Maple & Pine Supply Co.", *, rp: bool = True) -> Organisation:
    from numo9.tax.registrations import create_registration

    org = Organisation.objects.create(name=name)
    get_settings(org)
    OrganisationSettings._base_manager.filter(organisation=org).update(
        legal_name="Maple & Pine Supply Co. Ltd.",
        mailing_line1="120 King Street West",
        mailing_city="Toronto",
        mailing_province="ON",
        mailing_postal_code="M5H 1J9",
        phone="416 555 0100",
    )
    if rp:
        with org_context(org):
            create_registration(org, type="rp", number=RP)
    return org


def roe_worker(org: Organisation, **fields: Any) -> Any:
    values: dict[str, Any] = {
        "address_line1": "45 Queen Street East",
        "city": "Toronto",
        "province": "ON",
        "postal_code": "M5C 1R6",
        "hire_date": D(2026, 1, 5),
        **fields,
    }
    row = worker(org, **values)
    with org_context(org):
        pii.set_sin(row, SIN_A)
        row.save()
    return row


def make_roe(org: Organisation, *, periods: int | None = 14, **fields: Any) -> ROE:
    """A saved draft ROE; ``periods`` pay periods of 2,000.00 in 15C and 15B = their sum
    (bi-weekly: 15B counts 14 periods)."""
    values: dict[str, Any] = {
        "pay_period_type": "B",
        "first_day_worked": D(2026, 5, 11),
        "last_day_paid": D(2026, 11, 13),
        "final_pay_period_end": D(2026, 11, 20),
        "occupation": "Warehouse associate",
        "insurable_hours": Decimal("1050.00"),
        "reason": ROEReasonCode.objects.get(code=fields.pop("reason_code", "A00")),
        "contact_name": "Dana Roy",
        "contact_phone": "416 555 0142",
        **fields,
    }
    if "worker" not in values:
        values["worker"] = roe_worker(org)
    if periods is not None and "insurable_earnings" not in values:
        values["insurable_earnings"] = PERIOD * min(periods, 14)
    with org_context(org):
        roe = ROE(organisation=org, **values)
        roe.save()
        for number in range(1, (periods or 0) + 1):
            ROEPayPeriodEarning.objects.create(
                organisation=org, roe=roe, period_number=number, amount=PERIOD
            )
    return roe


def add_payment(roe: ROE, block: str, amount: str, **fields: Any) -> ROEPayment:
    with org_context(roe.organisation):
        row = ROEPayment(
            organisation=roe.organisation, roe=roe, block=block, amount=amount, **fields
        )
        row.save()
        return row
