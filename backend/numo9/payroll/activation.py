"""Activating an edition (N-12-T08): effective date, no overlap, supersede, audit.

``activate_edition(edition, effective_from=None, activated_by=None)`` puts a **validated**
edition in force from ``effective_from`` (default: the edition's own date; it must be in the
edition's tax year):

- the edition in force on that day (started before it) is **superseded** from that day — its
  ``effective_until`` becomes the new edition's start, so it keeps the pay dates before;
- editions starting on or after that day and before the next later edition are fully replaced
  (superseded with an empty period: ``effective_until = effective_from``) — a corrected edition
  for the same date;
- an edition already in force *later* stays: the new edition runs until it starts
  (``effective_until`` = its start), and is immediately recorded as superseded from then.

So exactly one edition is in force on any day — enforced again by the database
(``payroll_edition_no_overlap``, a GiST exclusion constraint on the in-force period). Activations
are serialised with a row lock on the in-force editions.

Two-person rule (phase-plan risk register): the person who uploaded the edition can't activate
it (``payroll.edition.same_person``); an activation without a person (``activated_by=None``: the
``load_payroll_edition`` command, CI fixtures) is allowed and audited as the system.

Every activation writes the edition's field diff (platform audit, ``PlatformAudited``) and a
``payroll.edition.activated`` event naming the editions it superseded; ``edition_activated`` is
sent after commit (the resolver cache listens, N-12-T09 / N-01-T05).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import django.dispatch
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit.service import record

from .models import IN_FORCE_STATUSES, EditionStatus, PayrollEdition, PayrollError

#: Sent after the activation commits: ``edition`` and ``superseded`` (list of editions).
edition_activated = django.dispatch.Signal()


def activate_edition(
    edition: PayrollEdition,
    effective_from: dt.date | None = None,
    activated_by: Any = None,
) -> PayrollEdition:
    start = effective_from or edition.effective_from
    if edition.status != EditionStatus.VALIDATED:
        raise PayrollError.on(
            "status",
            _("Only a validated edition can be activated (this one is %(status)s).")
            % {"status": EditionStatus(edition.status).label},
            "payroll.edition.transition",
        )
    if start.year != edition.tax_year:
        raise PayrollError.on(
            "effective_from",
            _("The effective date must be in the edition's tax year (%(year)s).")
            % {"year": edition.tax_year},
            "payroll.edition.effective_year",
        )
    person = activated_by if getattr(activated_by, "is_authenticated", False) else None
    if person is not None and edition.uploaded_by_id == person.pk:
        raise PayrollError.on(
            "activated_by",
            _(
                "The person who uploaded an edition can't activate it: another Platform Owner "
                "reviews the figures and activates it."
            ),
            "payroll.edition.same_person",
        )
    superseded: list[PayrollEdition] = []
    with transaction.atomic():
        locked = list(
            PayrollEdition._base_manager.select_for_update()
            .filter(status__in=IN_FORCE_STATUSES)
            .exclude(pk=edition.pk)
            .order_by("effective_from")
        )
        live = [
            e for e in locked if e.effective_until is None or e.effective_until > e.effective_from
        ]
        later = [e.effective_from for e in live if e.effective_from > start]
        next_start = min(later) if later else None
        now = timezone.now()
        for other in live:
            covers_start = other.effective_from < start and (
                other.effective_until is None or other.effective_until > start
            )
            replaced = start <= other.effective_from and (
                next_start is None or other.effective_from < next_start
            )
            if not (covers_start or replaced):
                continue
            other.effective_until = start if covers_start else other.effective_from
            if other.status == EditionStatus.ACTIVE:
                other.transition(EditionStatus.SUPERSEDED)
                other.superseded_at = now
            other.save()
            superseded.append(other)
        edition.effective_from = start
        edition.effective_until = next_start
        edition.transition(EditionStatus.ACTIVE)
        edition.activated_by = person
        edition.activated_at = now
        edition.save()
        if next_start is not None:
            # A later edition is already in force: this one applies until it starts.
            edition.transition(EditionStatus.SUPERSEDED)
            edition.superseded_at = now
            edition.save()
        record(
            "payroll.edition.activated",
            obj=edition,
            organisation=None,
            meta={
                "effective_from": start.isoformat(),
                "effective_until": next_start.isoformat() if next_start else None,
                "superseded": [str(e.public_id) for e in superseded],
            },
        )
        transaction.on_commit(
            lambda: edition_activated.send(
                sender=PayrollEdition, edition=edition, superseded=superseded
            )
        )
    return edition
