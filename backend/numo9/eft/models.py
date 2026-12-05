"""EFT originators (N-06-T02) — the settings a bank gives an organisation with its EFT service.

``EFTOriginator`` (AuditedModel + OrgOwnedModel, RLS): one per bank EFT service the organisation
sends files under. It holds everything that changes from bank to bank (docs/payments/cpa005.md
§7):

- ``name`` — the label in the bank selector ("RBC payroll"); ``purpose`` — ``payroll`` (N-06
  net pay) or ``payables`` (E-06 supplier payments); ``bank_account`` — the F-01 account the
  payments leave from (optional; when payroll and payables share an originator ID on the same
  account, their file creation numbers never collide, N-06-T06/T11);
- ``institution`` — the bank that receives the file (3 digits, Payments Canada member number);
- ``originator_id`` — the 10-character ID the bank assigned (**encrypted**, S-03
  ``EncryptedField``; ``originator_last4`` keeps the last four characters for masked lists);
- ``data_centre`` — the bank's 5-digit destination data centre;
- ``short_name`` (≤ 15) / ``long_name`` (≤ 30) — the names on the payees' statements;
- the return account — ``return_institution`` (3), ``return_transit`` (5) and
  ``return_account`` (1–12 digits, **encrypted**; ``return_account_last4`` for masked lists),
  where rejected payments come back;
- ``transaction_code`` — the CPA transaction code of the payments (``200`` payroll deposit by
  default); ``currency`` CAD / USD;
- the file variant — ``record_separator`` (crlf / lf / none), ``unused_segment_fill``
  (blank / zeros), ``uppercase``;
- ``active`` and ``is_default`` (at most one live default per purpose);
- ``last_file_number`` — the file creation number sequence (N-06-T06, ``numo9.eft.sequence``).

Encrypted values are recorded as ``{"masked": true}`` in the audit diff (AuditedModel), never in
clear; ``numo9.eft.originators`` is the one module that reads them in clear (for the builder).
"""

from __future__ import annotations

import re
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.security.fields import EncryptedField
from numo9.tenancy.models import OrgOwnedModel


class EFTError(ValidationError):
    """A refused EFT change: ``{field: [error]}`` with stable ``eft.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> EFTError:
        return cls({field: ValidationError(message, code=code, params=params or None)})


class OriginatorPurpose(models.TextChoices):
    PAYROLL = "payroll", _("Payroll direct deposit")
    PAYABLES = "payables", _("Supplier payments")


class RecordSeparator(models.TextChoices):
    CRLF = "crlf", _("CR LF after each record")
    LF = "lf", _("LF after each record")
    NONE = "none", _("No separator (continuous)")


class UnusedSegmentFill(models.TextChoices):
    BLANK = "blank", _("Blank")
    ZEROS = "zeros", _("Zeros in numeric fields")


class Currency(models.TextChoices):
    CAD = "CAD", _("Canadian dollar")
    USD = "USD", _("US dollar")


ORIGINATOR_ID = re.compile(r"^[A-Z0-9]{10}$")


class EFTOriginator(AuditedModel, OrgOwnedModel):
    """One bank EFT service of the organisation (module docstring)."""

    #: The cached last digits are masked in the log too (the encrypted fields are by default).
    audit_masked: ClassVar[frozenset[str]] = frozenset({"originator_last4", "return_account_last4"})
    #: Number allocations are recorded by the file's own event, not as a field diff.
    audit_exclude: ClassVar[frozenset[str]] = frozenset({"last_file_number"})

    name = models.CharField(_("name"), max_length=100)
    purpose = models.CharField(
        _("used for"),
        max_length=10,
        choices=OriginatorPurpose.choices,
        default=OriginatorPurpose.PAYROLL,
    )
    bank_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eft_originators",
        verbose_name=_("paid from"),
    )
    institution = models.CharField(_("bank (institution number)"), max_length=3)
    originator_id = EncryptedField(_("originator ID"), max_length=10)
    originator_last4 = models.CharField(_("originator ID (last 4)"), max_length=4, editable=False)
    data_centre = models.CharField(_("destination data centre"), max_length=5)
    short_name = models.CharField(_("short name"), max_length=15)
    long_name = models.CharField(_("long name"), max_length=30)
    return_institution = models.CharField(_("return institution number"), max_length=3)
    return_transit = models.CharField(_("return transit number"), max_length=5)
    return_account = EncryptedField(_("return account number"), max_length=12)
    return_account_last4 = models.CharField(
        _("return account (last 4)"), max_length=4, editable=False
    )
    transaction_code = models.CharField(_("transaction code"), max_length=3, default="200")
    currency = models.CharField(
        _("currency"), max_length=3, choices=Currency.choices, default=Currency.CAD
    )
    record_separator = models.CharField(
        _("record separator"),
        max_length=4,
        choices=RecordSeparator.choices,
        default=RecordSeparator.CRLF,
    )
    unused_segment_fill = models.CharField(
        _("unused segments"),
        max_length=5,
        choices=UnusedSegmentFill.choices,
        default=UnusedSegmentFill.BLANK,
    )
    uppercase = models.BooleanField(_("upper case only"), default=False)
    active = models.BooleanField(_("active"), default=True)
    is_default = models.BooleanField(_("default"), default=False)
    #: The last file creation number used (0 before the first file; N-06-T06,
    #: ``numo9.eft.sequence``): taken under a row lock, 1–9999 then back to 1.
    last_file_number = models.PositiveSmallIntegerField(
        _("last file creation number"), default=0, db_default=0, editable=False
    )

    class Meta:
        ordering = ("purpose", "name")
        verbose_name = _("EFT originator")
        verbose_name_plural = _("EFT originators")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="eft_originator_unique_name",
            ),
            models.UniqueConstraint(
                fields=("organisation", "purpose"),
                condition=models.Q(deleted_at__isnull=True, is_default=True),
                name="eft_originator_one_default",
            ),
            models.CheckConstraint(
                condition=models.Q(purpose__in=OriginatorPurpose.values),
                name="eft_originator_purpose_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(institution__regex=r"^[0-9]{3}$"),
                name="eft_originator_institution_digits",
            ),
            models.CheckConstraint(
                condition=models.Q(data_centre__regex=r"^[0-9]{5}$"),
                name="eft_originator_data_centre_digits",
            ),
            models.CheckConstraint(
                condition=models.Q(return_institution__regex=r"^[0-9]{3}$"),
                name="eft_originator_return_institution_digits",
            ),
            models.CheckConstraint(
                condition=models.Q(return_transit__regex=r"^[0-9]{5}$"),
                name="eft_originator_return_transit_digits",
            ),
            models.CheckConstraint(
                condition=models.Q(transaction_code__regex=r"^[0-9]{3}$"),
                name="eft_originator_transaction_code_digits",
            ),
            models.CheckConstraint(
                condition=models.Q(currency__in=Currency.values),
                name="eft_originator_currency_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(record_separator__in=RecordSeparator.values),
                name="eft_originator_separator_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(unused_segment_fill__in=UnusedSegmentFill.values),
                name="eft_originator_fill_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(short_name="") & ~models.Q(long_name=""),
                name="eft_originator_names_given",
            ),
            models.CheckConstraint(
                condition=models.Q(last_file_number__lte=9999),
                name="eft_originator_file_number_range",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        update_fields = kwargs.get("update_fields")
        if update_fields is None or {"originator_id", "return_account"} & set(update_fields):
            self.originator_last4 = (self.originator_id or "")[-4:]
            self.return_account_last4 = (self.return_account or "")[-4:]
            if update_fields is not None:
                kwargs["update_fields"] = {
                    *update_fields,
                    "originator_last4",
                    "return_account_last4",
                }
        super().save(*args, **kwargs)

    @property
    def originator_masked(self) -> str:
        return f"•••• {self.originator_last4}" if self.originator_last4 else ""

    @property
    def return_account_masked(self) -> str:
        return f"•••• {self.return_account_last4}" if self.return_account_last4 else ""

    def clean(self) -> None:
        super().clean()
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        if not (self.name or "").strip():
            refuse("name", _("Give the originator a name."), "eft.originator.name")
        if not ORIGINATOR_ID.match(self.originator_id or ""):
            refuse(
                "originator_id",
                _("The originator ID is 10 letters or digits, as your bank gave it."),
                "eft.originator.originator_id",
            )
        for field, size, label in (
            ("institution", 3, _("The institution number is 3 digits.")),
            ("data_centre", 5, _("The destination data centre is 5 digits.")),
            ("return_institution", 3, _("The institution number is 3 digits.")),
            ("return_transit", 5, _("The transit number is 5 digits.")),
            ("transaction_code", 3, _("The transaction code is 3 digits.")),
        ):
            value = getattr(self, field) or ""
            if not (value.isdigit() and len(value) == size):
                refuse(field, label, f"eft.originator.{field}")
        account = self.return_account or ""
        if not (account.isdigit() and 1 <= len(account) <= 12):
            refuse(
                "return_account",
                _("The account number is 1 to 12 digits."),
                "eft.originator.return_account",
            )
        for field, size in (("short_name", 15), ("long_name", 30)):
            value = (getattr(self, field) or "").strip()
            if not value or len(value) > size:
                refuse(
                    field,
                    _("Use 1 to %(size)s characters."),
                    f"eft.originator.{field}",
                    size=size,
                )
        if errors:
            raise ValidationError(errors)


# ---- generated files (N-06-T08) ----------------------------------------------------------------


class EFTFileStatus(models.TextChoices):
    GENERATED = "generated", _("Generated")
    SUPERSEDED = "superseded", _("Replaced")


class EFTFile(AuditedModel, OrgOwnedModel):
    """A CPA 005 file Numo9 wrote (N-06-T08).

    - ``originator`` (PROTECT) and ``file_creation_number`` — the sequence number it took;
    - ``source_type`` / ``source_id`` — what it pays (``payroll.payrun`` + the run's public id);
      ``pay_run`` links a payroll file to its run;
    - ``creation_date`` (in the A record) and ``due_date`` (the pay date);
    - ``content`` — the file itself, **encrypted** (S-03 ``EncryptedField``: it holds every
      payee's account number), with ``file_name`` and ``sha256`` (of the clear bytes, shown with
      the download so the person can compare it with the bank's);
    - ``payment_count`` / ``total`` — what the bank will move; ``excluded`` — the run's
      employees not in the file and why (pay by cheque, no net pay), names only, never bank
      numbers;
    - ``status`` — ``generated``, or ``superseded`` by a newer file of the same run
      (``superseded_by``, ``superseded_reason``, ``superseded_at``); at most one generated file
      per source;
    - ``download_count`` / ``last_downloaded_at``.

    Generation, replacement and every download are audited (``eft.file.*`` events); the content
    is left out of the field diff.
    """

    audit_exclude: ClassVar[frozenset[str]] = frozenset(
        {"content", "download_count", "last_downloaded_at"}
    )

    originator = models.ForeignKey(
        EFTOriginator,
        on_delete=models.PROTECT,
        related_name="files",
        verbose_name=_("EFT originator"),
    )
    source_type = models.CharField(_("source type"), max_length=40)
    source_id = models.CharField(_("source ID"), max_length=64)
    pay_run = models.ForeignKey(
        "payroll.PayRun",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eft_files",
        verbose_name=_("pay run"),
    )
    file_creation_number = models.PositiveSmallIntegerField(_("file creation number"))
    creation_date = models.DateField(_("creation date"))
    due_date = models.DateField(_("due date"))
    file_name = models.CharField(_("file name"), max_length=100)
    content = EncryptedField(_("file"))
    sha256 = models.CharField(_("checksum (SHA-256)"), max_length=64)
    payment_count = models.PositiveIntegerField(_("payments"))
    total = models.DecimalField(_("total"), max_digits=18, decimal_places=2)
    excluded = models.JSONField(_("not in the file"), default=list, blank=True)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=EFTFileStatus.choices,
        default=EFTFileStatus.GENERATED,
    )
    superseded_by = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="replaces",
        verbose_name=_("replaced by"),
    )
    superseded_reason = models.CharField(_("reason replaced"), max_length=300, blank=True)
    superseded_at = models.DateTimeField(_("replaced at"), null=True, blank=True)
    download_count = models.PositiveIntegerField(_("downloads"), default=0)
    last_downloaded_at = models.DateTimeField(_("last downloaded"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("EFT file")
        verbose_name_plural = _("EFT files")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "source_type", "source_id"),
                condition=models.Q(status="generated", deleted_at__isnull=True),
                name="eft_file_one_generated_per_source",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=EFTFileStatus.values),
                name="eft_file_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(file_creation_number__gte=1)
                & models.Q(file_creation_number__lte=9999),
                name="eft_file_number_range",
            ),
            models.CheckConstraint(
                condition=models.Q(payment_count__gte=1) & models.Q(total__gt=0),
                name="eft_file_pays_something",
            ),
            models.CheckConstraint(
                condition=models.Q(status="generated")
                | (models.Q(superseded_at__isnull=False) & ~models.Q(superseded_reason="")),
                name="eft_file_superseded_with_reason",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "source_type", "source_id"), name="eft_file_source"
            ),
        ]

    def __str__(self) -> str:
        return self.file_name
