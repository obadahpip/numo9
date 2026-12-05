"""Remitter profiles (N-07-T02): reading and changing the organisation's remitter type.

- ``profile_on(organisation, day)`` — the profile in force on ``day`` (None: no remitter type set
  for that date — remittances can't be computed and the screens say so);
- ``create_profile(organisation, registration=…, remitter_type=…, effective_from=…)`` — a profile
  (validated: an RP account of the organisation, dates in order, no overlap);
- ``change_remitter_type(organisation, remitter_type=…, effective_from=…)`` — the CRA changed the
  type (normally from 1 January, edge case of the N-07 card): the profile in force ends the day
  before ``effective_from`` and a new one starts, on the same RP account unless another is given.
  Refused when a profile already starts on or after that date (``remittances.profile.later``);
- ``update_profile`` (AMWA, note, end date), ``end_profile``, ``archive_profile`` (soft delete).

Every change is audited by ``AuditedModel`` with the acting person (``user``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.renumber import acting_as
from numo9.tenancy.context import org_context

from .models import RemittanceError, RemitterProfile

ONE_DAY = dt.timedelta(days=1)
EDITABLE = frozenset({"amwa", "amwa_year", "note", "effective_to"})


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def live(organisation: Any) -> Any:
    """The organisation's profiles not archived, newest first."""
    with org_context(organisation):
        return RemitterProfile.objects.filter(deleted_at__isnull=True).select_related(
            "registration"
        )


def profile_on(organisation: Any, day: dt.date) -> RemitterProfile | None:
    with org_context(organisation):
        found: RemitterProfile | None = (
            RemitterProfile.objects.filter(deleted_at__isnull=True, effective_from__lte=day)
            .exclude(effective_to__lt=day)
            .select_related("registration")
            .first()
        )
    return found


def _save(profile: RemitterProfile, user: Any) -> RemitterProfile:
    try:  # the overlap is checked by clean() with its own message (and by the database)
        profile.full_clean(
            exclude=["organisation", "created_by", "public_id"], validate_constraints=False
        )
    except RemittanceError:
        raise
    except ValidationError as error:
        raise RemittanceError(error.error_dict) from None
    with acting_as(_person(user)):
        profile.save()
    return profile


def create_profile(
    organisation: Any,
    *,
    registration: Any,
    remitter_type: str,
    effective_from: dt.date,
    effective_to: dt.date | None = None,
    amwa: Decimal | None = None,
    amwa_year: int | None = None,
    note: str = "",
    user: Any = None,
) -> RemitterProfile:
    with org_context(organisation), transaction.atomic():
        profile = RemitterProfile(
            organisation=organisation,
            registration=registration,
            remitter_type=remitter_type,
            effective_from=effective_from,
            effective_to=effective_to,
            amwa=amwa,
            amwa_year=amwa_year,
            note=note,
            created_by=_person(user),
        )
        return _save(profile, user)


def change_remitter_type(
    organisation: Any,
    *,
    remitter_type: str,
    effective_from: dt.date,
    registration: Any = None,
    amwa: Decimal | None = None,
    amwa_year: int | None = None,
    note: str = "",
    user: Any = None,
) -> RemitterProfile:
    """End the profile in force the day before ``effective_from`` and start a new one."""
    from numo9.tenancy.models import Organisation

    with org_context(organisation), transaction.atomic():
        Organisation.objects.select_for_update().filter(pk=organisation.pk).first()
        later = RemitterProfile.objects.filter(
            deleted_at__isnull=True, effective_from__gte=effective_from
        ).first()
        if later is not None:
            raise RemittanceError(
                {
                    "effective_from": [
                        RemittanceError(
                            _(
                                "A remitter profile already starts on %(date)s. Change or archive "
                                "it instead."
                            ),
                            code="remittances.profile.later",
                            params={"date": later.effective_from.isoformat()},
                        )
                    ]
                }
            )
        current = profile_on(organisation, effective_from)
        if current is not None:
            current.effective_to = effective_from - ONE_DAY
            _save(current, user)
        if registration is None:
            if current is None:
                raise RemittanceError(
                    {
                        "registration": [
                            RemittanceError(
                                _("Choose the RP payroll program account you remit under."),
                                code="remittances.profile.registration",
                            )
                        ]
                    }
                )
            registration = current.registration
        return create_profile(
            organisation,
            registration=registration,
            remitter_type=remitter_type,
            effective_from=effective_from,
            amwa=amwa,
            amwa_year=amwa_year,
            note=note,
            user=user,
        )


def update_profile(profile: RemitterProfile, *, user: Any = None, **fields: Any) -> RemitterProfile:
    unknown = set(fields) - EDITABLE
    if unknown:
        raise ValueError(f"Not editable on a remitter profile: {', '.join(sorted(unknown))}")
    with org_context(profile.organisation), transaction.atomic():
        current = RemitterProfile.objects.select_for_update().get(pk=profile.pk)
        for name, value in fields.items():
            setattr(current, name, value)
        return _save(current, user)


def end_profile(profile: RemitterProfile, effective_to: dt.date, *, user: Any = None) -> Any:
    return update_profile(profile, effective_to=effective_to, user=user)


def archive_profile(profile: RemitterProfile, *, user: Any = None) -> RemitterProfile:
    with org_context(profile.organisation), transaction.atomic(), acting_as(_person(user)):
        current: RemitterProfile = RemitterProfile.objects.select_for_update().get(pk=profile.pk)
        current.soft_delete()
        return current
