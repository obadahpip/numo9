"""ROE workflow (N-09-T07): ready, submit (serial number from ROE Web), amend.

- ``mark_ready(roe)`` — draft → ready once every block passes validation
  (``validation.require_valid``: ``roe.incomplete`` lists the errors);
- ``back_to_draft(roe)`` — ready → draft (to change it again);
- ``submit(roe, serial_number, submitted_on=None, user=None)`` — the employer submitted the ROE in
  ROE Web: records the serial number Service Canada gave it (W/M + 8 digits, ``roe.serial``; not
  already used by another ROE of the organisation, ``roe.serial_taken``), when and by whom;
  ready → submitted, and the ROE it amends (block 2) moves to amended. Numo9 never files the ROE
  itself;
- ``amend(roe, user=None)`` — a submitted ROE is corrected by an **amended ROE**: a new draft copy
  of its blocks, 15C pay periods and block 17 / 19 lines with ``amends`` (block 2) pointing to it.
  One open amendment at a time (``roe.amendment_open``); only a submitted ROE can be amended
  (``roe.amend_status``); the original becomes "amended" when the amendment is submitted.

Each step saves through the model (status machine, frozen filed ROEs) and is audited by the A-04
audit trail of ``ROE`` (status and serial changes).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    ROE,
    SERIAL_RE,
    RoeError,
    ROEPayment,
    ROEPayPeriodEarning,
    ROEStatus,
)
from .validation import require_valid

#: Fields an amendment does not copy from the ROE it amends.
NOT_COPIED = frozenset(
    {
        "id",
        "public_id",
        "status",
        "serial_number",
        "amends",
        "submitted_at",
        "submitted_by",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
    }
)


def _user(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def mark_ready(roe: ROE) -> ROE:
    require_valid(roe)
    with org_context(roe.organisation):
        roe.transition(ROEStatus.READY)
        roe.save()
    return roe


def back_to_draft(roe: ROE) -> ROE:
    with org_context(roe.organisation):
        roe.transition(ROEStatus.DRAFT)
        roe.save()
    return roe


def submit(roe: ROE, serial_number: str, *, submitted_at: Any = None, user: Any = None) -> ROE:
    serial = (serial_number or "").strip().upper().replace(" ", "")
    if not SERIAL_RE.match(serial):
        raise RoeError.on(
            "serial_number",
            _("An ROE serial number is W or M followed by 8 digits, e.g. W12345678."),
            "roe.serial",
        )
    if roe.status != ROEStatus.READY:
        raise RoeError.on(
            "status",
            _("Only an ROE marked ready can be recorded as submitted. Mark it ready first."),
            "roe.transition",
        )
    with transaction.atomic(), org_context(roe.organisation):
        if ROE.objects.filter(serial_number=serial).exclude(pk=roe.pk).exists():
            raise RoeError.on(
                "serial_number",
                _("Serial number %(serial)s is already recorded on another ROE.")
                % {"serial": serial},
                "roe.serial_taken",
            )
        require_valid(roe)
        roe.serial_number = serial
        roe.submitted_at = submitted_at or timezone.now()
        roe.submitted_by = _user(user)
        roe.transition(ROEStatus.SUBMITTED)
        roe.save()
        if roe.amends_id is not None:
            original = ROE.objects.select_for_update().get(pk=roe.amends_id)
            if original.status == ROEStatus.SUBMITTED:
                original.transition(ROEStatus.AMENDED)
                original.save()
    return roe


def open_amendment(roe: ROE) -> ROE | None:
    with org_context(roe.organisation):
        found: ROE | None = (
            ROE.objects.filter(
                amends=roe,
                status__in=[ROEStatus.DRAFT, ROEStatus.READY],
                deleted_at__isnull=True,
            )
            .order_by("-id")
            .first()
        )
    return found


def amend(roe: ROE, *, user: Any = None) -> ROE:
    """A new draft amending ``roe`` (module docstring)."""
    if roe.status != ROEStatus.SUBMITTED:
        raise RoeError.on(
            "status",
            _("Only a submitted ROE can be amended."),
            "roe.amend_status",
        )
    if open_amendment(roe) is not None:
        raise RoeError.on(
            "amends",
            _("An amended ROE is already being prepared for %(serial)s. Continue that one.")
            % {"serial": roe.serial_number},
            "roe.amendment_open",
        )
    values = {
        f.attname: getattr(roe, f.attname)
        for f in ROE._meta.concrete_fields
        if f.name not in NOT_COPIED and f.attname not in NOT_COPIED
    }
    with transaction.atomic(), org_context(roe.organisation):
        copy = ROE(**values, amends=roe, created_by=_user(user))
        copy.save()
        for period in roe.pay_periods.all():
            ROEPayPeriodEarning.objects.create(
                organisation=roe.organisation,
                roe=copy,
                period_number=period.period_number,
                amount=period.amount,
            )
        for payment in roe.payments.all():
            ROEPayment(
                organisation=roe.organisation,
                roe=copy,
                block=payment.block,
                code=payment.code,
                start_date=payment.start_date,
                end_date=payment.end_date,
                amount=payment.amount,
                period=payment.period,
            ).save()
    return copy
