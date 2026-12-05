"""Worker import (M-01-T15), on the B-03 import framework (as the contacts, items and fixed-asset
imports).

Entity ``people.worker``: a CSV or XLSX sheet whose columns map to the fields below (suggested from
English and French headers — the export's headers map back on their own). Rows match existing
workers by **External ID** (the stable id from the previous payroll system), then by **employee
number** — never by name — so re-importing the same file changes nothing: an unchanged row is
``unchanged``, a changed one an ``update`` with its ``[before, after]``. Updates are
non-destructive: a blank cell leaves the field as it is, ``__CLEAR__`` empties it (not a required
field).

Cells: type employee / contractor (French employé / entrepreneur, travailleur autonome), language
en / fr, provinces as codes or names, dates ``2026-07-01`` (or ``2026/07/01``), pay method direct
deposit / cheque (dépôt direct / chèque), status draft / active (new workers only — a status
change is a status action on the profile, M-01-T06). A new worker needs legal first and last
name, province of employment and hire date (checked per row, so a file that only updates — e.g.
External ID + phone — needs no name columns). A changed province of employment for an existing
worker is recorded as a move from the import day (M-01-T04).

The **SIN** is validated like the form (check digit, temporary SIN needs ``SIN expiry``, unique
among the organisation's active workers, also within the file): a bad one is an error naming the
row; the report never contains the number — a changed SIN shows as ``{"masked": true}``. Bank
details are not imported (they are entered on the profile or by the employee in self-service).

A dry run does all the work in a savepoint and rolls it back, so its report is exactly what the
import does. The import is one audit batch "Workers import: <file>".
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections.abc import Iterable, Mapping
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.audit.batch import audit_batch
from numo9.imports.fields import ImportEntity, ImportField
from numo9.imports.mapping import check_mapping
from numo9.imports.parser import Sheet
from numo9.imports.report import CLEAR_TOKEN, Action, ImportReport, RowResult
from numo9.ledger.renumber import acting_as
from numo9.orgsettings.validators import Province
from numo9.tenancy.context import current_org

from . import pii, provinces
from .models import PayMethod, Worker, WorkerStatus, WorkerType
from .sin import compact

WORKER_IMPORT = ImportEntity(
    "people.worker",
    gettext_lazy("Workers"),
    (
        ImportField(
            "external_id",
            gettext_lazy("External ID"),
            ("external reference", "legacy id", "old id", "source id", "payroll id"),
            ("identifiant externe", "id externe", "référence externe"),
            match_key=True,
        ),
        ImportField(
            "employee_number",
            gettext_lazy("Employee number"),
            ("employee no", "employee #", "emp no", "employee id", "number"),
            ("numéro d'employé", "no d'employé", "matricule"),
            match_key=True,
        ),
        ImportField(
            "legal_first_name",
            gettext_lazy("Legal first name"),
            ("first name", "given name", "first"),
            ("prénom", "prénom légal"),
        ),
        ImportField(
            "legal_last_name",
            gettext_lazy("Legal last name"),
            ("last name", "surname", "family name", "last"),
            ("nom", "nom de famille", "nom légal"),
        ),
        ImportField(
            "preferred_name", gettext_lazy("Preferred name"), ("nickname",), ("nom usuel",)
        ),
        ImportField("type", gettext_lazy("Type"), ("worker type",), ("type de travailleur",)),
        ImportField(
            "email",
            gettext_lazy("Email"),
            ("e-mail", "email address"),
            ("courriel", "adresse courriel"),
        ),
        ImportField("phone", gettext_lazy("Phone"), ("telephone", "phone number"), ("téléphone",)),
        ImportField(
            "date_of_birth",
            gettext_lazy("Date of birth"),
            ("dob", "birth date"),
            ("date de naissance",),
        ),
        ImportField("language", gettext_lazy("Language"), ("preferred language",), ("langue",)),
        ImportField(
            "address_line1", gettext_lazy("Address"), ("address line 1", "street"), ("adresse",)
        ),
        ImportField(
            "address_line2", gettext_lazy("Address line 2"), ("unit", "suite"), ("adresse ligne 2",)
        ),
        ImportField("city", gettext_lazy("City"), ("town",), ("ville",)),
        ImportField("province", gettext_lazy("Province"), ("prov",), ("province",)),
        ImportField(
            "postal_code", gettext_lazy("Postal code"), ("postcode", "postal"), ("code postal",)
        ),
        ImportField(
            "province_of_employment",
            gettext_lazy("Province of employment"),
            ("work province", "province employed", "tax province"),
            ("province d'emploi", "province de travail"),
        ),
        ImportField(
            "hire_date",
            gettext_lazy("Hire date"),
            ("start date", "date hired", "hired"),
            ("date d'embauche", "date d'entrée"),
        ),
        ImportField(
            "pay_method", gettext_lazy("Pay method"), ("payment method",), ("mode de paie",)
        ),
        ImportField("status", gettext_lazy("Status"), (), ("statut",)),
        ImportField(
            "sin",
            gettext_lazy("SIN"),
            ("social insurance number", "sin number"),
            ("nas", "numéro d'assurance sociale"),
        ),
        ImportField(
            "sin_expiry",
            gettext_lazy("SIN expiry"),
            ("sin expiry date", "temporary sin expiry"),
            ("date d'expiration du nas",),
        ),
    ),
)
ENTITY_KEY = WORKER_IMPORT.key
TEXT_FIELDS = (
    "external_id",
    "employee_number",
    "legal_first_name",
    "legal_last_name",
    "preferred_name",
    "email",
    "phone",
    "address_line1",
    "address_line2",
    "city",
    "postal_code",
)
DATE_FIELDS = ("date_of_birth", "hire_date", "sin_expiry")
REQUIRED_NEW = ("legal_first_name", "legal_last_name", "province_of_employment", "hire_date")
MASKED = {"masked": True}
DATE_PATTERN = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")


def _fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", plain.lower())


TYPES = {
    "employee": WorkerType.EMPLOYEE,
    "employe": WorkerType.EMPLOYEE,
    "contractor": WorkerType.CONTRACTOR,
    "entrepreneur": WorkerType.CONTRACTOR,
    "travailleurautonome": WorkerType.CONTRACTOR,
}
LANGUAGES = {"en": "en-ca", "english": "en-ca", "enca": "en-ca", "anglais": "en-ca"} | {
    "fr": "fr-ca",
    "french": "fr-ca",
    "frca": "fr-ca",
    "francais": "fr-ca",
}
PAY_METHODS = {
    "directdeposit": PayMethod.DIRECT_DEPOSIT,
    "deposit": PayMethod.DIRECT_DEPOSIT,
    "depotdirect": PayMethod.DIRECT_DEPOSIT,
    "cheque": PayMethod.CHEQUE,
    "check": PayMethod.CHEQUE,
}
STATUSES = {"draft": WorkerStatus.DRAFT, "brouillon": WorkerStatus.DRAFT} | {
    "active": WorkerStatus.ACTIVE,
    "actif": WorkerStatus.ACTIVE,
}
PROVINCES = (
    {_fold(code): code for code in Province.values}
    | {_fold(str(label)): code for code, label in Province.choices}
    | {"quebec": "QC", "pei": "PE"}
)


#: Cell vocabularies: field → (accepted words, error code, message).
CHOICES: dict[str, tuple[Mapping[str, Any], str, Any]] = {
    "type": (TYPES, "people.import.type", gettext_lazy("Use employee or contractor.")),
    "language": (LANGUAGES, "people.import.language", gettext_lazy("Use en or fr.")),
    "province": (
        PROVINCES,
        "people.import.province",
        gettext_lazy("Use a province code like ON or QC."),
    ),
    "province_of_employment": (
        PROVINCES,
        "people.import.province",
        gettext_lazy("Use a province code like ON or QC."),
    ),
    "pay_method": (
        PAY_METHODS,
        "people.import.pay_method",
        gettext_lazy("Use direct deposit or cheque."),
    ),
    "status": (STATUSES, "people.import.status", gettext_lazy("Use draft or active.")),
}


class _DryRun(Exception):
    pass


class _RowFailed(Exception):
    pass


def _cells(sheet: Sheet, columns: Mapping[str, str]) -> Iterable[tuple[int, dict[str, str]]]:
    index = {header: position for position, header in enumerate(sheet.headers)}
    mapped = [(index[h], f) for h, f in columns.items() if f and h in index]
    for row in sheet.rows:
        yield (
            row.number,
            {f: (row.cells[p] if p < len(row.cells) else "").strip() for p, f in mapped},
        )


def _date(raw: str) -> dt.date | None:
    found = DATE_PATTERN.match(raw[:10])
    if not found:
        return None
    try:
        return dt.date(int(found[1]), int(found[2]), int(found[3]))
    except ValueError:
        return None


def _choice(table: Mapping[str, Any], raw: str) -> Any:
    return table.get(_fold(raw))


def _shown(value: Any) -> Any:
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


def _find(cells: Mapping[str, str]) -> Worker | None:
    rows = Worker.objects.filter(deleted_at__isnull=True)
    if cells.get("external_id"):
        found: Worker | None = rows.filter(external_id__iexact=cells["external_id"]).first()
        if found is not None:
            return found
    if cells.get("employee_number"):
        return rows.filter(employee_number__iexact=cells["employee_number"]).first()
    return None


def _values(cells: Mapping[str, str], result: RowResult) -> dict[str, Any]:
    """The row's cells as model values (blank → absent, __CLEAR__ → empty)."""
    values: dict[str, Any] = {}
    for key, raw in cells.items():
        if not raw:
            continue
        if raw == CLEAR_TOKEN:
            values[key] = None if key in DATE_FIELDS else ""
            continue
        if key in TEXT_FIELDS:
            values[key] = raw
        elif key in DATE_FIELDS:
            parsed = _date(raw)
            if parsed is None:
                result.fail(key, "people.import.date", _("Write the date as 2026-07-01."))
            values[key] = parsed
        elif key in CHOICES:
            table, code, message = CHOICES[key]
            found = _choice(table, raw)
            if found is None:
                result.fail(key, code, str(message))
            values[key] = found
        elif key == "sin":
            values[key] = compact(raw)
    return values


def _import_row(cells: Mapping[str, str], result: RowResult, seen_sins: dict[str, int]) -> None:
    values = _values(cells, result)
    if result.action == Action.ERROR:
        raise _RowFailed
    worker = _find(cells)
    creating = worker is None
    if worker is None:
        missing = [f for f in REQUIRED_NEW if not values.get(f)]
        for field in missing:
            result.fail(
                field,
                "people.import.required",
                _("A new worker needs %(field)s.") % {"field": WORKER_IMPORT.field(field).label},
            )
        if missing:
            raise _RowFailed
        worker = Worker(organisation=current_org(), status=WorkerStatus.DRAFT)
    elif "status" in values and values["status"] != worker.status:
        result.fail(
            "status",
            "people.import.status_change",
            _("Change an existing worker's status on their profile (status actions)."),
        )
        raise _RowFailed

    sin = values.pop("sin", None)
    if sin:
        first = seen_sins.setdefault(sin, result.row)
        if first != result.row:
            result.fail(
                "sin",
                "people.import.duplicate_sin",
                _("Row %(row)s of this file already has this SIN.") % {"row": first},
            )
            raise _RowFailed
    moved_to = None
    if not creating and values.get("province_of_employment"):
        moved_to = values.pop("province_of_employment")
        if moved_to == worker.province_of_employment:
            moved_to = None
    changes: dict[str, list[Any]] = {}
    for key, new in values.items():
        old = getattr(worker, key)
        if creating:
            if new not in (None, ""):
                changes[key] = [None, _shown(new)]
            setattr(worker, key, new)
        elif (old or None) != (new or None):
            changes[key] = [_shown(old), _shown(new)]
            setattr(worker, key, new if new is not None or key in DATE_FIELDS else "")
    if moved_to:
        changes["province_of_employment"] = [worker.province_of_employment, moved_to]
    if sin is not None:
        before = pii.has_sin(worker)
        if creating or pii.plain_sin(worker) != sin:
            if sin or before:
                changes["sin"] = [MASKED if before else None, MASKED if sin else None]
            pii.set_sin(worker, sin)
    result.label = worker.display_name
    result.key = result.key or worker.employee_number
    if not changes:
        result.action = Action.UNCHANGED
        return
    try:
        worker.full_clean()
    except ValidationError as error:
        for field, problems in error.message_dict.items():
            for message in problems:
                result.fail(field if field != "__all__" else "", "people.import.invalid", message)
        raise _RowFailed from None
    worker.save()
    if moved_to:
        # A move recorded from today (M-01-T04): the history stays contiguous.
        provinces.change_province(worker, moved_to, timezone.localdate())
    result.action = Action.CREATE if creating else Action.UPDATE
    result.changes = changes
    result.key = result.key or worker.employee_number


def import_workers(
    sheet: Sheet,
    columns: Mapping[str, str],
    *,
    apply: bool = False,
    actor: Any = None,
    filename: str = "",
) -> ImportReport:
    """Dry-run (default) or apply a mapped worker sheet (module docstring)."""
    organisation = current_org()
    if organisation is None:
        raise ValueError("Import workers only with an active organisation.")
    check_mapping(ENTITY_KEY, columns)
    report = ImportReport(ENTITY_KEY, applied=apply)
    seen: dict[str, int] = {}
    seen_sins: dict[str, int] = {}
    label = _("Workers import: %(file)s") % {"file": filename or sheet.name}
    try:
        with (
            acting_as(actor),
            transaction.atomic(),
            audit_batch(label, organisation=organisation, meta={"file": filename}),
        ):
            for number, cells in _cells(sheet, columns):
                key = cells.get("external_id") or cells.get("employee_number") or ""
                result = RowResult(number, key)
                report.rows.append(result)
                if key:
                    first = seen.setdefault(key.casefold(), number)
                    if first != number:
                        result.fail(
                            "external_id" if cells.get("external_id") else "employee_number",
                            "people.import.duplicate_row",
                            _("Row %(row)s already has this worker.") % {"row": first},
                        )
                        continue
                try:
                    with transaction.atomic():
                        _import_row(cells, result, seen_sins)
                except _RowFailed:
                    result.action = Action.ERROR
            if not apply:
                raise _DryRun
    except _DryRun:
        pass
    return report
