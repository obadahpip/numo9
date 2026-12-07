"""Loader — payroll year-to-date per employee per box (T-01-T43), from the client's payroll
export (Xero Canada has no payroll: this file comes from the payroll system used until now).

Each row is one employee's year-to-date as at the day before the conversion date — gross pay
(T4 box 14), pensionable / insurable earnings (boxes 26, 24, 56), CPP / CPP2 / QPP / QPP2 / EI /
QPIP contributions (boxes 16, 16A, 17, 17A, 18, 55) with the employer's share, income tax (box
22) — stored as the worker's ``payroll.YtdOpening`` for the tax year. The N-04 YTD accumulator
adds it for every later pay date of that year, so **the next pay run respects the yearly
maxima** (CPP stops at its maximum when it was reached elsewhere).

The employee is the N-01 worker with the row's employee number, else email, else legal name —
an employee who isn't in Numo9 yet is rejected with the name (add the worker first). The tax
year is the row's, else the year of the day before the conversion date. Re-import: equal
amounts → skip, changed amounts → update (one opening per worker per tax year, audited).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Q, Value
from django.db.models.functions import Concat
from django.utils.translation import gettext as _

from numo9.payroll.ytd_opening import AMOUNT_FIELDS, YtdOpening

from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from . import common
from .common import LoadError, SourceRow

NAME = "payroll_ytd"
EXPORT_TYPES = (ExportType.PAYROLL_YTD,)
ORDER = 98
EXTERNAL_TYPE = "payroll_ytd"


def worker_for(row: SourceRow) -> Any:
    from numo9.people.models import Worker

    workers = Worker.objects.filter(deleted_at__isnull=True)
    if row.text("employee_number"):
        found = workers.filter(employee_number__iexact=row.text("employee_number")).first()
        if found is not None:
            return found
    if row.text("email"):
        found = workers.filter(email__iexact=row.text("email")).first()
        if found is not None:
            return found
    name = " ".join(row.text("employee").replace(",", " ").split()).casefold()
    named = workers.annotate(
        full=Concat("legal_first_name", Value(" "), "legal_last_name"),
        reverse=Concat("legal_last_name", Value(" "), "legal_first_name"),
    ).filter(Q(full__iexact=name) | Q(reverse__iexact=name))
    return named.first()


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    for file_name, row_no, reason in common.rejected_rows(batch, ExportType.PAYROLL_YTD):
        report.reject(file_name, row_no, reason)
    as_at = batch.conversion_date - dt.timedelta(days=1)
    for source in common.rows(batch, ExportType.PAYROLL_YTD):

        def write(row: SourceRow = source) -> str:
            worker = worker_for(row)
            if worker is None:
                raise LoadError(
                    _("%(employee)s isn't an employee in Numo9: add the worker, then import again.")
                    % {"employee": row.text("employee")}
                )
            year = int(Decimal(str(row.get("tax_year") or as_at.year)))
            amounts = {
                f: format(row.amount(f), "f") for f in AMOUNT_FIELDS if row.get(f) is not None
            }
            found = YtdOpening.objects.filter(worker=worker, tax_year=year).first()
            if found is not None and found.amounts == amounts and found.as_at == as_at:
                common.written(batch, row, found)
                return "skip"
            opening = found or YtdOpening(
                organisation=batch.organisation, worker=worker, tax_year=year
            )
            opening.as_at, opening.amounts, opening.source = as_at, amounts, "xero_import"
            opening.full_clean(exclude=["organisation", "worker"])
            opening.save()
            common.link(batch, opening, EXTERNAL_TYPE, f"{worker.public_id}:{year}")
            common.written(batch, row, opening)
            return "create" if found is None else "update"

        common.each(batch, report, source, write)
    return report
