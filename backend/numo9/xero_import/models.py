"""Xero importer models (T-01).

- ``ImportBatch`` (T-01-T04) — one migration of an organisation's books from Xero: the
  conversion date, the status along the wizard (draft → checked → mapped → dry_run →
  importing → imported → finalised, or undone), who started it and the latest figures
  (``stats``). **One active batch per organisation** (not finalised, not undone — database
  constraint ``xero_batch_one_active``); ``kind`` is ``conversion`` (the first migration) or
  ``history`` (a later import into unlocked periods, T-01-T49 rule).
- ``ImportFile`` (T-01-T04) — one uploaded export of a batch: what it is (``export_type``, from
  the T-01-T10 detector or chosen), where it is stored (``file_key`` under the organisation's
  A-06 prefix), how it is read (``encoding``, ``delimiter``, ``sheet``, ``header_row``,
  ``date_format``), its ``row_count`` and ``sha256`` — the same file twice in a batch is refused
  (``xero_file_unique_sha``).

Organisation records (``OrgOwnedModel``, forced row-level security) with their changes in the
audit log (A-04).
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.managers import OrgScopedManager
from numo9.tenancy.models import OrgOwnedModel, PracticeOwnedModel


class ImportSource(models.TextChoices):
    XERO = "xero", _("Xero")


class BatchKind(models.TextChoices):
    CONVERSION = "conversion", _("Conversion import")
    HISTORY = "history", _("History import")


class BatchStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    CHECKED = "checked", _("Files checked")
    MAPPED = "mapped", _("Mappings reviewed")
    DRY_RUN = "dry_run", _("Dry run done")
    IMPORTING = "importing", _("Importing")
    IMPORTED = "imported", _("Imported")
    FINALISED = "finalised", _("Finalised")
    UNDONE = "undone", _("Undone")


#: A batch in one of these is over: the organisation may start another.
CLOSED_STATUSES: frozenset[str] = frozenset({BatchStatus.FINALISED, BatchStatus.UNDONE})


class ExportType(models.TextChoices):
    """The Xero exports the importer reads (phase plan §1.2(3)) and the tax rates list."""

    CHART_OF_ACCOUNTS = "chart_of_accounts", _("Chart of accounts")
    CONTACTS = "contacts", _("Contacts")
    ITEMS = "items", _("Items")
    SALES_INVOICES = "sales_invoices", _("Sales invoices and credit notes")
    BILLS = "bills", _("Bills and supplier credits")
    MANUAL_JOURNALS = "manual_journals", _("Manual journals")
    ACCOUNT_TRANSACTIONS = "account_transactions", _("Account transactions (bank lines)")
    FIXED_ASSETS = "fixed_assets", _("Fixed asset register")
    TRIAL_BALANCE = "trial_balance", _("Trial balance")
    AGED_RECEIVABLES = "aged_receivables", _("Aged receivables detail")
    AGED_PAYABLES = "aged_payables", _("Aged payables detail")
    TAX_RATES = "tax_rates", _("Tax rates list")
    #: Not a Xero export (Xero Canada has no payroll): the client's payroll system's
    #: year-to-date per employee (T-01-T43).
    PAYROLL_YTD = "payroll_ytd", _("Payroll year-to-date by employee")
    UNKNOWN = "unknown", _("Unknown file")


class ImportBatchQuerySet(models.QuerySet["ImportBatch"]):
    def active(self) -> ImportBatchQuerySet:
        return self.filter(deleted_at__isnull=True).exclude(status__in=CLOSED_STATUSES)


#: Organisation-scoped (A-01-T04) with ``active()``.
ImportBatchManager = OrgScopedManager.from_queryset(ImportBatchQuerySet)


class ImportBatch(AuditedModel, OrgOwnedModel):
    """An organisation's import of its books from Xero exports (T-01, Move to Numo9): source,
    kind, conversion date, status and figures."""

    source = models.CharField(
        _("source"), max_length=10, choices=ImportSource.choices, default=ImportSource.XERO
    )
    kind = models.CharField(
        _("kind"), max_length=12, choices=BatchKind.choices, default=BatchKind.CONVERSION
    )
    conversion_date = models.DateField(
        _("conversion date"),
        help_text=_("The first day the organisation's books are kept in Numo9."),
    )
    status = models.CharField(
        _("status"), max_length=12, choices=BatchStatus.choices, default=BatchStatus.DRAFT
    )
    stats = models.JSONField(_("figures"), default=dict, blank=True)

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"stats"})

    objects: ClassVar[Any] = ImportBatchManager()

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("import batch")
        verbose_name_plural = _("import batches")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation"],
                condition=models.Q(deleted_at__isnull=True)
                & ~models.Q(status__in=sorted(CLOSED_STATUSES)),
                name="xero_batch_one_active",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=BatchStatus.values), name="xero_batch_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=ImportSource.values),
                name="xero_batch_source_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_source_display()} · {self.conversion_date.isoformat()}"

    @property
    def is_active(self) -> bool:
        return self.deleted_at is None and self.status not in CLOSED_STATUSES


class FileStatus(models.TextChoices):
    UPLOADED = "uploaded", _("Uploaded")
    PARSING = "parsing", _("Reading rows")
    PARSED = "parsed", _("Rows read")
    FAILED = "failed", _("Couldn't be read")


class ImportFile(AuditedModel, OrgOwnedModel):
    """One export file uploaded to a Xero import batch (T-01): detected export type, stored
    file, encoding / delimiter / sheet, header row, date format, row count and parse status."""

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"parsed_chunks", "row_stats", "parse_key"})

    batch = models.ForeignKey(
        ImportBatch, on_delete=models.PROTECT, related_name="files", verbose_name=_("batch")
    )
    name = models.CharField(_("file name"), max_length=255)
    export_type = models.CharField(
        _("export type"), max_length=24, choices=ExportType.choices, default=ExportType.UNKNOWN
    )
    file_key = models.CharField(_("storage key"), max_length=500)
    size = models.PositiveBigIntegerField(_("size"))
    mime = models.CharField(_("type"), max_length=120, blank=True)
    sha256 = models.CharField(_("SHA-256"), max_length=64)
    encoding = models.CharField(_("encoding"), max_length=20, blank=True)
    delimiter = models.CharField(_("delimiter"), max_length=2, blank=True)
    sheet = models.CharField(_("sheet"), max_length=100, blank=True)
    header_row = models.PositiveIntegerField(_("header row"), null=True, blank=True)
    date_format = models.CharField(_("date format"), max_length=20, blank=True)
    row_count = models.PositiveIntegerField(_("rows"), default=0)
    #: A report's date (T-01-T33): the trial balance / aged receivables / aged payables "as at",
    #: the end of an account-transactions period. Read from the title rows; editable.
    as_at = models.DateField(_("as at"), null=True, blank=True)
    status = models.CharField(
        _("status"), max_length=10, choices=FileStatus.choices, default=FileStatus.UPLOADED
    )
    #: The parse the stored rows belong to (file SHA-256 + mapping + date format, T-01-T14) and
    #: the chunks of it already written — a restarted job skips them.
    parse_key = models.CharField(_("parse key"), max_length=64, blank=True)
    parsed_chunks = models.JSONField(_("chunks read"), default=list, blank=True)
    row_stats = models.JSONField(_("rows by status"), default=dict, blank=True)
    columns = models.JSONField(
        _("column mapping"),
        default=dict,
        blank=True,
        help_text=_('File header → field, "" for a column that is not imported (T-01-T12).'),
    )

    class Meta:
        ordering = ("batch", "created_at")
        verbose_name = _("import file")
        verbose_name_plural = _("import files")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["batch", "sha256"],
                condition=models.Q(deleted_at__isnull=True),
                name="xero_file_unique_sha",
            ),
            models.CheckConstraint(
                condition=models.Q(export_type__in=ExportType.values),
                name="xero_file_type_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "export_type": self.export_type, "rows": self.row_count}


class RowStatus(models.TextChoices):
    OK = "ok", _("OK")
    WARNING = "warning", _("Warning")
    REJECTED = "rejected", _("Rejected")
    SKIPPED = "skipped", _("Skipped")


class ImportRow(OrgOwnedModel):
    """One data row of an import file (T-01-T05): the cells as read (``raw`` — header → text),
    the row after its schema (``parsed``, T-01-T13), its ``status`` and ``messages``
    (``[{"field", "code", "message"}]``) and, once a loader has written it, the record it became
    (``target_ct`` + ``target_id``, the record's public id).

    Files reach 100k rows and more, so the table is **hash-partitioned by batch** (16
    partitions, ``numo9.xero_import.partitions``): primary key ``(batch, id)``, ``id`` from the
    sequence ``xero_import_importrow_id_seq``; every query is per batch and reads one partition.
    ``(batch, file, row_no)`` is unique, so a parser chunk that runs again (a restarted job,
    T-01-T14) inserts nothing twice. Rows are bulk-written by the parser: no public id, creator,
    soft delete or audit line of their own (the batch and the file carry those).
    """

    pk = models.CompositePrimaryKey("batch", "id")
    id = models.BigIntegerField(
        _("row ID"),
        editable=False,
        db_default=models.Func(models.Value("xero_import_importrow_id_seq"), function="nextval"),
    )
    batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        verbose_name=_("batch"),
    )
    file = models.ForeignKey(
        ImportFile,
        on_delete=models.PROTECT,
        related_name="rows",
        db_index=False,
        verbose_name=_("file"),
    )
    row_no = models.PositiveIntegerField(_("row"))
    raw = models.JSONField(_("cells"), default=dict)
    parsed = models.JSONField(_("parsed values"), default=dict, blank=True)
    status = models.CharField(
        _("status"), max_length=10, choices=RowStatus.choices, default=RowStatus.OK
    )
    messages = models.JSONField(_("messages"), default=list, blank=True)
    target_ct = models.ForeignKey(
        "contenttypes.ContentType",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        db_index=False,
        verbose_name=_("record type"),
    )
    target_id = models.CharField(_("record"), max_length=64, blank=True)

    public_id = None  # type: ignore[assignment]
    created_by = None
    deleted_at = None

    class Meta:
        ordering = ("file_id", "row_no")
        verbose_name = _("import row")
        verbose_name_plural = _("import rows")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            # Includes the partition key (a unique constraint of a partitioned table must).
            models.UniqueConstraint(
                fields=("batch", "file", "row_no"), name="xero_row_unique_per_file"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=RowStatus.values), name="xero_row_status_valid"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("batch", "status"), name="xero_row_batch_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.file_id} #{self.row_no} {self.status}"


class ExternalRef(OrgOwnedModel):
    """A Numo9 record's identity in the source system (T-01-T06): Xero's stable ID of an account,
    contact, invoice, journal… (``external_type`` + ``external_id``) → the record it was imported
    as (``target_ct`` + ``target_id``, the record's public id). Unique per organisation, source,
    type and ID (``xero_ref_unique``), so a re-import finds the record it made instead of
    creating a second one (gap #21 — never matched by name). ``batch`` is the import that made
    the link (undo removes the links of its batch, T-01-T48)."""

    source = models.CharField(
        _("source"), max_length=10, choices=ImportSource.choices, default=ImportSource.XERO
    )
    external_type = models.CharField(_("source record type"), max_length=40)
    external_id = models.CharField(_("source ID"), max_length=255)
    target_ct = models.ForeignKey(
        "contenttypes.ContentType",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("record type"),
    )
    target_id = models.CharField(_("record"), max_length=64)
    batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="external_refs",
        verbose_name=_("batch"),
    )

    class Meta:
        ordering = ("source", "external_type", "external_id")
        verbose_name = _("external reference")
        verbose_name_plural = _("external references")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "source", "external_type", "external_id"),
                name="xero_ref_unique",
            ),
            models.CheckConstraint(
                condition=~models.Q(external_id=""), name="xero_ref_id_required"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "target_ct", "target_id"), name="xero_ref_target_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.source}:{self.external_type}:{self.external_id}"


class DecisionKind(models.TextChoices):
    ACCOUNT = "account", _("Account")
    TAX = "tax", _("Tax code")
    GIFI = "gifi", _("GIFI code")
    CONTACT = "contact", _("Contact")
    ITEM = "item", _("Item")
    ASSET = "asset", _("Fixed asset")
    COLUMN = "column", _("Column")


class Decision(models.TextChoices):
    PENDING = "pending", _("To review")
    ACCEPTED = "accepted", _("Accepted")
    CHANGED = "changed", _("Changed")
    SKIPPED = "skipped", _("Skipped")


class MappingDecision(AuditedModel, OrgOwnedModel):
    """One automatic proposal of a batch and the person's answer (T-01-T07): ``kind`` (account,
    tax, GIFI, contact, item, asset, column), ``source_key`` (what it is about: an account code,
    a Xero tax rate name, a ContactID…), the ``suggestion`` (JSON) with its ``reason`` (the text
    people read — "no silent decisions", phase plan §3.1-4), then ``decision`` pending → accepted
    / changed / skipped with the ``final`` values used by the loaders, ``decided_by`` and
    ``decided_at``. One decision per (batch, kind, source key). Every change is in the audit log
    (A-04), so who accepted which retype is on record."""

    batch = models.ForeignKey(
        ImportBatch, on_delete=models.PROTECT, related_name="decisions", verbose_name=_("batch")
    )
    kind = models.CharField(_("kind"), max_length=10, choices=DecisionKind.choices)
    source_key = models.CharField(_("source"), max_length=255)
    suggestion = models.JSONField(_("suggestion"), default=dict, blank=True)
    reason = models.TextField(_("reason"), blank=True)
    decision = models.CharField(
        _("decision"), max_length=10, choices=Decision.choices, default=Decision.PENDING
    )
    final = models.JSONField(_("final values"), default=dict, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("decided by"),
    )
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)

    class Meta:
        ordering = ("batch", "kind", "source_key")
        verbose_name = _("mapping decision")
        verbose_name_plural = _("mapping decisions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("batch", "kind", "source_key"),
                condition=models.Q(deleted_at__isnull=True),
                name="xero_decision_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=DecisionKind.values), name="xero_decision_kind_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(decision="pending") | models.Q(decided_at__isnull=False),
                name="xero_decision_dated",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("batch", "kind", "decision"), name="xero_decision_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.source_key}: {self.decision}"

    @property
    def is_decided(self) -> bool:
        return self.decision != Decision.PENDING


class ImportMappingProfile(AuditedModel, PracticeOwnedModel):
    """A practice's saved column mapping for one Xero export type with non-standard headers
    (T-01-T12): ``columns`` = file header → field key (``""`` = not imported), ``header_key`` =
    the headers' fingerprint (B-03 ``header_key``: order, case and accents aside), so the next
    file with the same headers — in **any** organisation the practice serves — maps itself.
    Names are unique per practice and export type. A practice record (it holds header names,
    no client data); organisations without a practice keep theirs as B-03 ``ImportMapping``."""

    export_type = models.CharField(_("export type"), max_length=24, choices=ExportType.choices)
    name = models.CharField(_("name"), max_length=80)
    columns = models.JSONField(_("columns"), default=dict)
    header_key = models.CharField(_("headers fingerprint"), max_length=64, editable=False)
    use_count = models.PositiveIntegerField(_("times used"), default=0)
    last_used_at = models.DateTimeField(_("last used"), null=True, blank=True)

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"header_key", "use_count", "last_used_at"})

    class Meta:
        ordering = ("-last_used_at", "name")
        verbose_name = _("import mapping profile")
        verbose_name_plural = _("import mapping profiles")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "practice",
                "export_type",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="xero_profile_name_unique",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("practice", "export_type", "header_key"), name="xero_profile_headers_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.export_type} · {self.name}"
