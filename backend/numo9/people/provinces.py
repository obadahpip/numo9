"""Province of employment over time (M-01-T04).

- ``province_on(worker, day)`` — the province in force on that day (``None`` before the hire
  date's row);
- ``change_province(worker, province, effective_from)`` — the worker moves: the open row ends the
  day before, a new open row starts that day (same day as the open row's start → that row's
  province is replaced). A change before the latest row's start is refused
  (``people.province.backdated``): history is edited, not rewritten by a move. Then
  ``Worker.province_of_employment`` is set to the province in force today (the worker list's
  filter and the profile read it).
"""

from __future__ import annotations

import datetime as dt

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.orgsettings.validators import Province

from .models import PeopleError, Worker, WorkerProvinceHistory


def province_on(worker: Worker, day: dt.date) -> str | None:
    row = (
        WorkerProvinceHistory.objects.filter(worker=worker, effective_from__lte=day)
        .exclude(effective_to__lt=day)
        .values_list("province", flat=True)
        .first()
    )
    return row


def current_province(worker: Worker, today: dt.date | None = None) -> str:
    """Today's province; before the hire date, the first row's."""
    today = today or timezone.localdate()
    found = province_on(worker, today)
    if found:
        return found
    first = (
        WorkerProvinceHistory.objects.filter(worker=worker)
        .order_by("effective_from")
        .values_list("province", flat=True)
        .first()
    )
    return first or worker.province_of_employment


def history(worker: Worker) -> list[WorkerProvinceHistory]:
    return list(WorkerProvinceHistory.objects.filter(worker=worker).order_by("effective_from"))


@transaction.atomic
def change_province(
    worker: Worker, province: str, effective_from: dt.date, today: dt.date | None = None
) -> WorkerProvinceHistory:
    if province not in Province.values:
        raise PeopleError.on(
            "province", _("Choose a province or territory."), "people.province.invalid"
        )
    if effective_from < worker.hire_date:
        raise PeopleError.on(
            "effective_from",
            _("The province can't change before the hire date (%(hire)s)."),
            "people.province.before_hire",
            hire=worker.hire_date.isoformat(),
        )
    rows = WorkerProvinceHistory.objects.select_for_update().filter(worker=worker)
    latest: WorkerProvinceHistory | None = rows.order_by("-effective_from").first()
    if latest is not None and effective_from < latest.effective_from:
        raise PeopleError.on(
            "effective_from",
            _("A move can't start before the latest province change (%(start)s)."),
            "people.province.backdated",
            start=latest.effective_from.isoformat(),
        )
    if latest is not None and effective_from == latest.effective_from:
        latest.province = province
        latest.save(update_fields=["province", "updated_at"])
        row = latest
    else:
        if latest is not None:
            latest.effective_to = effective_from - dt.timedelta(days=1)
            latest.save(update_fields=["effective_to", "updated_at"])
        row = WorkerProvinceHistory.objects.create(
            organisation_id=worker.organisation_id,
            worker=worker,
            province=province,
            effective_from=effective_from,
        )
    current = current_province(worker, today)
    if worker.province_of_employment != current:
        worker.province_of_employment = current
        worker.save(update_fields=["province_of_employment", "updated_at"])
    return row
