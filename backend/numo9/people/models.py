"""People — the worker master (M-01).

``Worker`` — one record per person the organisation pays, employee or contractor (``type``):

- identity: ``legal_first_name`` / ``legal_last_name`` (as on the SIN record — slips and ROE print
  them), ``preferred_name`` (what screens show when set), ``date_of_birth``, ``language`` (EN/FR:
  stubs, slips and letters in this language);
- contact and home address: ``email``, ``phone`` (E.164), ``address_line1`` / ``address_line2``,
  ``city``, ``province`` and ``postal_code`` (Canada Post format; the first letter must belong to
  the province — never "State" / "ZIP");
- ``external_id`` — the stable id from the previous payroll system (unique in the organisation
  among live workers; the import matches on it first, M-01-T15);
- employment: ``employee_number`` (unique in the organisation among live workers; the next
  ``E-0001``-style number when left empty), ``province_of_employment`` (required: it selects the
  provincial tax tables and, for Québec, QPP / QPIP — its effective-dated history is
  ``WorkerProvinceHistory``, M-01-T04), ``hire_date``, ``termination_date`` (not before the hire
  date), ``status`` (Draft → Active ⇄ On leave → Terminated, M-01-T06), ``pay_method`` (direct
  deposit or cheque);
- ``contact`` — the B-01 contact used for T4A slips and expense reimbursements (optional);
- sensitive data (M-01-T03), stored with the S-03 ``EncryptedField`` (AES-256-GCM envelope
  encryption, key ring ``NUMO9_FIELD_ENCRYPTION_KEYS`` / ``_ACTIVE_KEY``, one data key per value,
  the column name as associated data): ``sin`` and the direct-deposit ``bank_institution`` (3
  digits), ``bank_transit`` (5) and ``bank_account`` (7–12). ``sin_last3`` keeps the last three
  digits in clear so lists show ``*** *** 286`` without decrypting anything. Read and write them
  only through ``numo9.people.pii`` (masks for screens, the plain value for the audited reveal
  and, later, slips / ROE / EFT); ``sin_expiry`` — required for a temporary SIN (first digit 9),
  validated by ``numo9.people.sin`` (M-01-T05) with the check digit and uniqueness; the audit
  log records "changed" only (A-04 masks encrypted fields and SIN / bank names).

Workers are never deleted: ``soft_delete()`` archives one (posted pay runs keep pointing at it; CRA
six-year retention).
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, ClassVar

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from numo9.accounts.models import Locale
from numo9.audit.mixins import AuditedModel
from numo9.orgsettings.validators import (
    Province,
    normalise_phone,
    normalise_postal_code,
    validate_postal_code,
    validate_postal_code_province,
)
from numo9.security.fields import EncryptedField
from numo9.tenancy.models import OrgOwnedModel

EMPLOYEE_NUMBER_MAX = 20
EMPLOYEE_NUMBER = re.compile(r"^E-(\d+)$")


class PeopleError(ValidationError):
    """A refused change to a people record: ``{field: [error]}`` with stable ``people.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> PeopleError:
        return cls({field: ValidationError(message, code=code, params=params or None)})


class WorkerType(models.TextChoices):
    EMPLOYEE = "employee", _("Employee")
    CONTRACTOR = "contractor", _("Contractor")


class WorkerStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    ACTIVE = "active", _("Active")
    ON_LEAVE = "on_leave", _("On leave")
    TERMINATED = "terminated", _("Terminated")


class PayMethod(models.TextChoices):
    DIRECT_DEPOSIT = "direct_deposit", _("Direct deposit")
    CHEQUE = "cheque", _("Cheque")


def check_bank(
    institution: str | None,
    transit: str | None,
    account: str | None,
    refuse: Any,
    *,
    required: bool = False,
) -> None:
    """Direct-deposit details: all three or none (all three when ``required``); 3-digit
    institution, 5-digit transit, 7–12-digit account (Payments Canada formats). Problems go to
    ``refuse(field, message, code, **params)`` (people.bank.incomplete / people.bank.format)."""
    parts = {
        "bank_institution": (institution or "", 3, 3),
        "bank_transit": (transit or "", 5, 5),
        "bank_account": (account or "", 7, 12),
    }
    if not required and not any(value for value, _low, _high in parts.values()):
        return
    for field, (value, low, high) in parts.items():
        if not value:
            refuse(field, _("Enter all three bank numbers."), "people.bank.incomplete")
        elif not value.isdigit() or not low <= len(value) <= high:
            refuse(
                field,
                _("Use %(low)s to %(high)s digits.") if low != high else _("Use %(low)s digits."),
                "people.bank.format",
                low=low,
                high=high,
            )


class Worker(AuditedModel, OrgOwnedModel):
    """An employee or contractor of the organisation (module docstring)."""

    type = models.CharField(
        _("type"), max_length=12, choices=WorkerType.choices, default=WorkerType.EMPLOYEE
    )
    employee_number = models.CharField(
        _("employee number"),
        max_length=EMPLOYEE_NUMBER_MAX,
        blank=True,
        help_text=_("Unique in the organisation; the next number is used when left empty."),
    )
    external_id = models.CharField(
        _("external ID"),
        max_length=100,
        blank=True,
        default="",
        db_default="",
        help_text=_("Stable id from the previous payroll system; imports match on it."),
    )
    legal_first_name = models.CharField(_("legal first name"), max_length=100)
    legal_last_name = models.CharField(_("legal last name"), max_length=100)
    preferred_name = models.CharField(_("preferred name"), max_length=100, blank=True)
    date_of_birth = models.DateField(_("date of birth"), null=True, blank=True)
    language = models.CharField(
        _("language"), max_length=5, choices=Locale.choices, default=Locale.EN_CA
    )
    email = models.EmailField(_("email"), blank=True)
    phone = models.CharField(_("telephone"), max_length=20, blank=True)
    address_line1 = models.CharField(_("address line 1"), max_length=200, blank=True)
    address_line2 = models.CharField(_("address line 2"), max_length=200, blank=True)
    city = models.CharField(_("city"), max_length=100, blank=True)
    province = models.CharField(_("province"), max_length=2, choices=Province.choices, blank=True)
    postal_code = models.CharField(_("postal code"), max_length=7, blank=True)
    province_of_employment = models.CharField(
        _("province of employment"), max_length=2, choices=Province.choices
    )
    hire_date = models.DateField(_("hire date"))
    termination_date = models.DateField(_("termination date"), null=True, blank=True)
    status = models.CharField(
        _("status"), max_length=12, choices=WorkerStatus.choices, default=WorkerStatus.DRAFT
    )
    pay_method = models.CharField(
        _("pay method"), max_length=16, choices=PayMethod.choices, default=PayMethod.CHEQUE
    )
    # Sensitive (M-01-T03): encrypted at rest, masked everywhere; see numo9.people.pii.
    sin = EncryptedField(_("SIN"), max_length=9, blank=True, default="", db_default="")
    sin_expiry = models.DateField(_("SIN expiry date"), null=True, blank=True)
    sin_last3 = models.CharField(
        _("SIN last three digits"), max_length=3, blank=True, default="", db_default=""
    )
    bank_institution = EncryptedField(
        _("bank institution number"), max_length=3, blank=True, default="", db_default=""
    )
    bank_transit = EncryptedField(
        _("bank transit number"), max_length=5, blank=True, default="", db_default=""
    )
    bank_account = EncryptedField(
        _("bank account number"), max_length=12, blank=True, default="", db_default=""
    )
    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="workers",
        verbose_name=_("linked contact"),
    )
    # Emergency contact (M-06-T05): kept up to date by the employee in self-service.
    emergency_contact_name = models.CharField(
        _("emergency contact"), max_length=150, blank=True, default="", db_default=""
    )
    emergency_contact_relationship = models.CharField(
        _("relationship"), max_length=60, blank=True, default="", db_default=""
    )
    emergency_contact_phone = models.CharField(
        _("emergency contact telephone"), max_length=20, blank=True, default="", db_default=""
    )

    #: The encrypted columns are masked by type ("SIN changed", no value); the cached last three
    #: digits follow the SIN, so they add nothing to the history (M-01-T08).
    audit_exclude: ClassVar[frozenset[str]] = frozenset({"sin_last3"})
    #: A SIN typed into a free-text field (address, name…) is scrubbed from the diff (M-01-T07).
    audit_scrub_text: ClassVar[bool] = True

    class Meta:
        ordering = ("legal_last_name", "legal_first_name", "id")
        # Context: "worker" is also a background-job process elsewhere (another French word).
        verbose_name = pgettext_lazy("people", "worker")
        verbose_name_plural = pgettext_lazy("people", "workers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("employee_number"),
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(employee_number=""),
                name="people_worker_number_unique",
            ),
            models.UniqueConstraint(
                "organisation",
                Lower("external_id"),
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(external_id=""),
                name="people_worker_external_id_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(termination_date__isnull=True)
                | models.Q(termination_date__gte=models.F("hire_date")),
                name="people_worker_termination_after_hire",
            ),
            models.CheckConstraint(
                condition=models.Q(type__in=WorkerType.values),
                name="people_worker_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=WorkerStatus.values),
                name="people_worker_status_valid",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="people_worker_org_status"),
            models.Index(
                fields=("organisation", "legal_last_name"), name="people_worker_org_last_name"
            ),
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def display_name(self) -> str:
        """ "Preferred name" when set (``Gigi Okafor``), else the legal first and last name."""
        first = self.preferred_name or self.legal_first_name
        return f"{first} {self.legal_last_name}".strip()

    @property
    def legal_name(self) -> str:
        return f"{self.legal_first_name} {self.legal_last_name}".strip()

    @property
    def is_quebec(self) -> bool:
        """Québec employment: QPP instead of CPP and QPIP premiums (N-04 reads this)."""
        return self.province_of_employment == Province.QC

    # Validation --------------------------------------------------------------------------------
    def clean_fields(self, exclude: Any = None) -> None:
        from .sin import compact

        # "046 454 286" is typed with spaces: the 9-digit limit applies to the digits.
        if self.sin:
            self.sin = compact(self.sin)
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        self.legal_first_name = (self.legal_first_name or "").strip()
        self.legal_last_name = (self.legal_last_name or "").strip()
        self.preferred_name = (self.preferred_name or "").strip()
        self.employee_number = (self.employee_number or "").strip()
        if not self.legal_first_name:
            refuse("legal_first_name", _("Enter the legal first name."), "people.worker.required")
        if not self.legal_last_name:
            refuse("legal_last_name", _("Enter the legal last name."), "people.worker.required")
        if not self.province_of_employment:
            refuse(
                "province_of_employment",
                _("Choose the province of employment: it selects the tax tables."),
                "people.worker.province_required",
            )
        if self.termination_date and self.hire_date and self.termination_date < self.hire_date:
            refuse(
                "termination_date",
                _("The termination date can't be before the hire date (%(hire)s)."),
                "people.worker.termination_before_hire",
                hire=self.hire_date.isoformat(),
            )
        self.postal_code = normalise_postal_code(self.postal_code)
        try:
            validate_postal_code(self.postal_code)
            validate_postal_code_province(self.postal_code, self.province)
        except ValidationError as error:
            errors.setdefault("postal_code", []).append(error)
        if self.phone:
            try:
                self.phone = normalise_phone(self.phone)
            except ValidationError as error:
                errors.setdefault("phone", []).append(error)
        if self.emergency_contact_phone:
            try:
                self.emergency_contact_phone = normalise_phone(self.emergency_contact_phone)
            except ValidationError as error:
                errors.setdefault("emergency_contact_phone", []).append(error)
        if self.employee_number and self._number_taken(self.employee_number):
            refuse(
                "employee_number",
                _("Employee number %(number)s is already used in this organisation."),
                "people.worker.number_taken",
                number=self.employee_number,
            )
        self._clean_bank(refuse)
        self._clean_sin(errors)
        if errors:
            raise PeopleError(errors)

    def _clean_sin(self, errors: dict[str, list[ValidationError]]) -> None:
        """M-01-T05: format, check digit, temporary SIN expiry, unique among active workers."""
        from .sin import compact, errors_for

        self.sin = compact(self.sin)
        self.sin_last3 = self.sin[-3:] if self.sin else ""
        for field, problems in errors_for(self, self.sin, self.sin_expiry).items():
            errors.setdefault(field, []).extend(problems)

    def _clean_bank(self, refuse: Any) -> None:
        check_bank(self.bank_institution, self.bank_transit, self.bank_account, refuse)

    def _number_taken(self, number: str) -> bool:
        others = Worker.objects.filter(
            organisation_id=self.organisation_id,
            employee_number__iexact=number,
            deleted_at__isnull=True,
        )
        if self.pk:
            others = others.exclude(pk=self.pk)
        return others.exists()

    def next_employee_number(self) -> str:
        """``E-0001``, then one more than the highest ``E-n`` in the organisation."""
        numbers = Worker._base_manager.filter(
            organisation_id=self.organisation_id, employee_number__regex=r"^E-[0-9]+$"
        ).values_list("employee_number", flat=True)
        highest = max((int(n[2:]) for n in numbers), default=0)
        return f"E-{highest + 1:04d}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        adding = self._state.adding
        if not self.employee_number:
            self.employee_number = self.next_employee_number()
        with transaction.atomic():
            super().save(*args, **kwargs)
            if adding and self.province_of_employment:
                # The first province of employment runs from the hire date (M-01-T04).
                WorkerProvinceHistory.objects.create(
                    organisation_id=self.organisation_id,
                    worker=self,
                    province=self.province_of_employment,
                    effective_from=self.hire_date,
                )
            if adding and self.status != WorkerStatus.DRAFT:
                # Created already employed (an import): its first period (M-01-T06).
                EmploymentPeriod.objects.create(
                    organisation_id=self.organisation_id,
                    worker=self,
                    start_date=self.hire_date,
                    end_date=self.termination_date,
                )


class DateRange(models.Func):
    """``daterange(from, to, '[]')`` — both days included; a null end is open."""

    function = "DATERANGE"
    output_field = DateRangeField()


class WorkerProvinceHistory(OrgOwnedModel):
    """The worker's province of employment from ``effective_from`` to ``effective_to`` (both
    included; empty = still in force) — M-01-T04. A worker who moves mid-year is taxed by the
    province in force on each pay date (N-04). Rows of a worker never overlap (database
    exclusion constraint); ``numo9.people.provinces`` adds and resolves them, and keeps
    ``Worker.province_of_employment`` equal to today's row."""

    worker = models.ForeignKey(
        Worker,
        on_delete=models.PROTECT,
        related_name="province_history",
        verbose_name=_("worker"),
    )
    province = models.CharField(_("province"), max_length=2, choices=Province.choices)
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)

    class Meta:
        ordering = ("worker", "effective_from")
        verbose_name = _("province of employment")
        verbose_name_plural = _("provinces of employment")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="people_province_window",
            ),
            ExclusionConstraint(
                name="people_province_no_overlap",
                index_type="GIST",
                expressions=[
                    ("worker", RangeOperators.EQUAL),
                    (
                        DateRange("effective_from", "effective_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                violation_error_code="people.province.overlap",
                violation_error_message=_(
                    "Another province of employment is already in force on some of these days."
                ),
            ),
        ]

    def __str__(self) -> str:
        end = self.effective_to.isoformat() if self.effective_to else "…"
        return f"{self.province} [{self.effective_from.isoformat()}, {end}]"


class EmploymentPeriod(OrgOwnedModel):
    """One stretch of employment, hire to termination (M-01-T06). A rehire opens a new period
    and keeps the earlier ones, so history and the year's YTD stay with the same worker; leave
    doesn't end a period. Periods of a worker never overlap (exclusion constraint); at most one is
    open (``end_date`` empty)."""

    worker = models.ForeignKey(
        Worker,
        on_delete=models.PROTECT,
        related_name="employment_periods",
        verbose_name=_("worker"),
    )
    start_date = models.DateField(_("start date"))
    end_date = models.DateField(_("end date"), null=True, blank=True)
    termination_reason = models.CharField(_("termination reason"), max_length=200, blank=True)

    class Meta:
        ordering = ("worker", "start_date")
        verbose_name = _("employment period")
        verbose_name_plural = _("employment periods")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(end_date__isnull=True)
                | models.Q(end_date__gte=models.F("start_date")),
                name="people_period_window",
            ),
            models.UniqueConstraint(
                "worker",
                condition=models.Q(end_date__isnull=True),
                name="people_period_one_open",
            ),
            ExclusionConstraint(
                name="people_period_no_overlap",
                index_type="GIST",
                expressions=[
                    ("worker", RangeOperators.EQUAL),
                    (
                        DateRange("start_date", "end_date", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                violation_error_code="people.period.overlap",
                violation_error_message=_("Employment periods of a worker can't overlap."),
            ),
        ]

    def __str__(self) -> str:
        end = self.end_date.isoformat() if self.end_date else "…"
        return f"{self.start_date.isoformat()} – {end}"


DEPARTMENT_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,19}$")


class Department(AuditedModel, OrgOwnedModel):
    """A department of the organisation (M-02-T02): a tree through ``parent``.

    - ``code`` — short, unique in the organisation with case ignored among live departments
      (``OPS``, ``WHS-N``: letters, digits, ``_ . -``, 20 characters);
    - ``name``;
    - ``parent`` — the department it sits under (empty = top level); never itself or one of its
      own sub-departments (``numo9.people.structure.check_parent``, M-02-T03);
    - ``tracking_option`` — the cost centre: payroll journal lines carry the tracking category
      ``department`` with this option (M-02-T07); the code when left empty.

    Archiving is a soft delete, refused while people are assigned to its positions (M-02-T08).
    """

    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("name"), max_length=120)
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
        verbose_name=_("parent department"),
    )
    tracking_option = models.CharField(
        _("cost centre (tracking option)"),
        max_length=64,
        blank=True,
        help_text=_("Payroll journal lines carry department = this value; the code when empty."),
    )

    class Meta:
        ordering = ("code",)
        verbose_name = _("department")
        verbose_name_plural = _("departments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("code"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_department_code_unique",
            ),
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("id")),
                name="people_department_not_own_parent",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        self.code = (self.code or "").strip()
        self.name = (self.name or "").strip()
        self.tracking_option = (self.tracking_option or "").strip()
        if not DEPARTMENT_CODE.match(self.code):
            errors.setdefault("code", []).append(
                ValidationError(
                    _("Use up to 20 letters, digits, _ . or -, starting with a letter or digit."),
                    code="people.department.code_format",
                )
            )
        elif (
            Department.objects.filter(
                organisation_id=self.organisation_id,
                code__iexact=self.code,
                deleted_at__isnull=True,
            )
            .exclude(pk=self.pk)
            .exists()
        ):
            errors.setdefault("code", []).append(
                ValidationError(
                    _("Department code %(code)s is already used."),
                    code="people.department.code_taken",
                    params={"code": self.code},
                )
            )
        if not self.name:
            errors.setdefault("name", []).append(
                ValidationError(_("Give the department a name."), code="people.department.name")
            )
        if self.pk and self.tracking_option:
            self._check_tracking_change(errors)
        if self.parent_id is not None:
            from .structure import check_parent

            try:
                check_parent(self, self.parent)
            except PeopleError as error:
                for field, problems in error.error_dict.items():
                    errors.setdefault(field, []).extend(problems)
        if errors:
            raise PeopleError(errors)

    def _check_tracking_change(self, errors: dict[str, list[ValidationError]]) -> None:
        """M-02-T07: an option journal lines already carry stays (reports group by it)."""
        from .tracking import option_in_use

        before = (
            Department._base_manager.filter(pk=self.pk)
            .values_list("tracking_option", flat=True)
            .first()
        )
        if (
            before
            and before != self.tracking_option
            and option_in_use(self.organisation_id, before)
        ):
            errors.setdefault("tracking_option", []).append(
                ValidationError(
                    _(
                        "Journal lines already carry department %(option)s: the cost centre "
                        "can't change (the code and name can)."
                    ),
                    code="people.department.tracking_in_use",
                    params={"option": before},
                )
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.tracking_option:
            self.tracking_option = self.code
        super().save(*args, **kwargs)


class Position(AuditedModel, OrgOwnedModel):
    """A position in a department (M-02-T04): ``title`` (unique in its department with case
    ignored among live positions), ``fte`` — full-time equivalents budgeted (``6.0`` pickers;
    above 0), and the pay grade range ``pay_grade_min`` / ``pay_grade_max`` (annual amounts,
    optional, minimum not above maximum). Workers hold positions through ``WorkerAssignment``
    (M-02-T05). Archive = soft delete."""

    title = models.CharField(_("title"), max_length=120)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="positions",
        verbose_name=_("department"),
    )
    fte = models.DecimalField(_("FTE"), max_digits=6, decimal_places=2, default=Decimal("1.00"))
    pay_grade_min = models.DecimalField(
        _("pay grade minimum"), max_digits=12, decimal_places=2, null=True, blank=True
    )
    pay_grade_max = models.DecimalField(
        _("pay grade maximum"), max_digits=12, decimal_places=2, null=True, blank=True
    )

    class Meta:
        ordering = ("department", "title")
        # Context: elsewhere "position" is an order (tab position), another French word.
        verbose_name = pgettext_lazy("people", "position")
        verbose_name_plural = _("positions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "department",
                Lower("title"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_position_title_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(fte__gt=0), name="people_position_fte_positive"
            ),
            models.CheckConstraint(
                condition=(models.Q(pay_grade_min__isnull=True) | models.Q(pay_grade_min__gte=0))
                & (models.Q(pay_grade_max__isnull=True) | models.Q(pay_grade_max__gte=0)),
                name="people_position_grade_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(pay_grade_min__isnull=True)
                | models.Q(pay_grade_max__isnull=True)
                | models.Q(pay_grade_max__gte=models.F("pay_grade_min")),
                name="people_position_grade_order",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        self.title = (self.title or "").strip()
        if not self.title:
            refuse("title", _("Give the position a title."), "people.position.title")
        elif self.department_id and (
            Position.objects.filter(
                department_id=self.department_id,
                title__iexact=self.title,
                deleted_at__isnull=True,
            )
            .exclude(pk=self.pk)
            .exists()
        ):
            refuse(
                "title",
                _("This department already has a position called %(title)s."),
                "people.position.title_taken",
                title=self.title,
            )
        if self.department_id and self.department.deleted_at is not None:
            refuse("department", _("Choose a live department."), "people.position.department")
        if self.fte is not None and self.fte <= 0:
            refuse("fte", _("FTE is above zero, e.g. 1.0 or 0.5."), "people.position.fte")
        for field in ("pay_grade_min", "pay_grade_max"):
            value = getattr(self, field)
            if value is not None and value < 0:
                refuse(field, _("Enter an amount of zero or more."), "people.position.grade")
        if (
            self.pay_grade_min is not None
            and self.pay_grade_max is not None
            and self.pay_grade_max < self.pay_grade_min
        ):
            refuse(
                "pay_grade_max",
                _("The maximum (%(max)s) is below the minimum (%(min)s)."),
                "people.position.grade_order",
                max=f"{self.pay_grade_max:,.2f}",
                min=f"{self.pay_grade_min:,.2f}",
            )
        if errors:
            raise PeopleError(errors)


class WorkerAssignment(AuditedModel, OrgOwnedModel):
    """A worker in a position from ``effective_from`` to ``effective_to`` (both included; empty =
    current) with their manager (M-02-T05). ``is_primary`` marks the assignment that drives the
    org chart, the department on payroll lines and approvals; a worker has **at most one primary
    assignment on any day** (GiST exclusion ``people_assignment_one_primary``). Secondary (matrix)
    assignments may overlap. The manager is another worker; no loops in the manager chain
    (M-02-T06). ``numo9.people.assignments`` creates and resolves them."""

    worker = models.ForeignKey(
        Worker, on_delete=models.PROTECT, related_name="assignments", verbose_name=_("worker")
    )
    position = models.ForeignKey(
        Position,
        on_delete=models.PROTECT,
        related_name="assignments",
        verbose_name=pgettext_lazy("people", "position"),
    )
    manager = models.ForeignKey(
        Worker,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reports",
        verbose_name=_("manager"),
    )
    is_primary = models.BooleanField(_("primary"), default=True)
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)

    class Meta:
        ordering = ("worker", "-is_primary", "effective_from")
        verbose_name = _("assignment")
        verbose_name_plural = _("assignments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="people_assignment_window",
            ),
            models.CheckConstraint(
                condition=~models.Q(manager=models.F("worker")),
                name="people_assignment_not_own_manager",
            ),
            ExclusionConstraint(
                name="people_assignment_one_primary",
                index_type="GIST",
                expressions=[
                    ("worker", RangeOperators.EQUAL),
                    (
                        DateRange("effective_from", "effective_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=models.Q(is_primary=True, deleted_at__isnull=True),
                violation_error_code="people.assignment.overlap",
                violation_error_message=_(
                    "The worker already has a primary assignment on some of these days."
                ),
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "manager"), name="people_assignment_manager"),
        ]

    def __str__(self) -> str:
        end = self.effective_to.isoformat() if self.effective_to else "…"
        return f"{self.position} [{self.effective_from.isoformat()}, {end}]"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        if self.effective_to and self.effective_from and self.effective_to < self.effective_from:
            refuse(
                "effective_to",
                _("The end can't be before the start."),
                "people.assignment.window",
            )
        if self.manager_id is not None and self.manager_id == self.worker_id:
            refuse("manager", _("A worker can't be their own manager."), "people.assignment.self")
        if self.position_id and self.position.deleted_at is not None:
            refuse("position", _("Choose a live position."), "people.assignment.position")
        if self.is_primary and self.worker_id and self.effective_from and self._overlaps():
            refuse(
                "effective_from",
                _("The worker already has a primary assignment on some of these days."),
                "people.assignment.overlap",
            )
        if (
            self.is_primary
            and self.manager_id is not None
            and self.manager_id != self.worker_id
            and self.effective_from
            and "manager" not in errors
        ):
            from .assignments import check_manager

            try:
                check_manager(self.worker, self.manager, self.effective_from, self.effective_to)
            except PeopleError as error:
                for field, problems in error.error_dict.items():
                    errors.setdefault(field, []).extend(problems)
        if errors:
            raise PeopleError(errors)

    def _overlaps(self) -> bool:
        others = WorkerAssignment.objects.filter(
            worker_id=self.worker_id, is_primary=True, deleted_at__isnull=True
        ).exclude(pk=self.pk)
        others = others.filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=self.effective_from)
        )
        if self.effective_to is not None:
            others = others.filter(effective_from__lte=self.effective_to)
        return others.exists()


class DirectDepositSource(models.TextChoices):
    SELF_SERVICE = "self_service", _("Self-service")
    HR = "hr", _("HR or payroll")


class DirectDepositStatus(models.TextChoices):
    PENDING = "pending", _("Pending verification")
    VERIFIED = "verified", _("Verified")
    REJECTED = "rejected", _("Rejected")
    SUPERSEDED = "superseded", _("Superseded")


class DirectDepositSubmission(AuditedModel, OrgOwnedModel):
    """Bank details for direct deposit as submitted — by the employee in self-service or by HR /
    payroll — with a void cheque or bank letter attached (A-06), waiting for verification
    (M-04-T07). The numbers are S-03 ``EncryptedField``s, read and written only through
    ``numo9.people.pii``; ``account_last4`` keeps the mask (``•••• 4521``). Verifying (by someone
    other than the submitter) copies them onto the worker; a new submission supersedes a pending
    one; a rejection needs a reason. The audit log records the change, never the numbers. Flow in
    ``numo9.people.direct_deposit``."""

    worker = models.ForeignKey(
        Worker,
        on_delete=models.PROTECT,
        related_name="direct_deposit_submissions",
        verbose_name=_("worker"),
    )
    bank_institution = EncryptedField(_("bank institution number"), max_length=3, blank=True)
    bank_transit = EncryptedField(_("bank transit number"), max_length=5, blank=True)
    bank_account = EncryptedField(_("bank account number"), max_length=12, blank=True)
    account_last4 = models.CharField(_("account last four digits"), max_length=4, blank=True)
    source = models.CharField(_("source"), max_length=14, choices=DirectDepositSource.choices)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=DirectDepositStatus.choices,
        default=DirectDepositStatus.PENDING,
    )
    submitted_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("submitted by"),
    )
    reviewed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reviewed by"),
    )
    reviewed_at = models.DateTimeField(_("reviewed at"), null=True, blank=True)
    rejection_reason = models.CharField(_("rejection reason"), max_length=300, blank=True)

    #: The last digits follow the encrypted account: nothing to add to the history.
    audit_exclude: ClassVar[frozenset[str]] = frozenset({"account_last4"})
    audit_scrub_text: ClassVar[bool] = True

    class Meta:
        ordering = ("worker", "-created_at")
        verbose_name = _("direct-deposit submission")
        verbose_name_plural = _("direct-deposit submissions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("worker",),
                condition=models.Q(status="pending", deleted_at__isnull=True),
                name="people_direct_deposit_one_pending",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=DirectDepositStatus.values),
                name="people_direct_deposit_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=DirectDepositSource.values),
                name="people_direct_deposit_source_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="rejected") | ~models.Q(rejection_reason=""),
                name="people_direct_deposit_rejection_reason",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker} — •••• {self.account_last4} ({self.get_status_display()})"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        check_bank(
            self.bank_institution, self.bank_transit, self.bank_account, refuse, required=True
        )
        if errors:
            raise PeopleError(errors)


# Models defined in their own modules, registered with the app here: onboarding / offboarding
# checklists (M-04) and worker classification (N-11).
from .checklist_models import (  # noqa: E402, F401
    ChecklistTask,
    ChecklistTemplate,
    WorkerChecklist,
    WorkerChecklistItem,
)
from .classification_models import (  # noqa: E402, F401
    ClassificationAssessment,
    ClassificationFactorSet,
    Factor,
    FactorAnswer,
    FactorQuestion,
)
from .selfservice_models import (  # noqa: E402, F401  (self-service link and settings, M-06)
    ProfileChangeRequest,
    SelfServiceSettings,
    WorkerUser,
)
from .td1_models import TD1Claim  # noqa: E402, F401  (TD1 claims, M-04-T04)
