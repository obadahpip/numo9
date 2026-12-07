"""Shared document models (D-01-T01): the abstract header and line every sales and purchase
document inherits — quotes, invoices, recurring invoices, credit notes (D-02…D-04) and, in E-02,
bills, purchase orders and supplier credits.

``DocumentBase`` (header):

- ``contact`` — the customer or supplier (B-01); ``date`` and ``due_date`` (required on save by
  the editors, D-01-T17; resolved from ``terms`` by ``numo9.documents.due_dates``);
- ``terms`` — the payment term from the master list (B-01-T05);
- ``currency`` — the document currency (R-01: the contact's by default) and ``exchange_rate``,
  one unit of it in the base currency (R-02-T01; 1 for a base-currency document);
- ``tax_mode`` — exclusive / inclusive / no tax (the same three as spend money);
- ``ship_to_country`` / ``ship_to_province`` — the document ship-to that places the supply
  (G-02); empty → the contact's own addresses;
- ``discount_type`` / ``discount_value`` — the document-level discount (amount or %),
  allocated pro-rata to lines for tax (D-01-T05);
- ``subtotal`` / ``discount_total`` / ``tax_total`` / ``total`` — the stored result of the
  ``DocumentCalculator`` (server-authoritative);
- ``version`` — bumped on every saved change (optimistic concurrency for the editors).

``DocumentLineBase`` (line): ``position``, ``item`` (D-01-T02 stub), ``description``,
``quantity`` (4 decimals), ``unit_price`` (4 decimals), line discount (amount or %), ``account``,
``tax_code`` (a version, G-01), ``tax_overridden`` (the "changed from default" dot, G-02),
``tracking``, ``project`` (J-01) and the calculated ``net`` / ``tax_amount`` / ``amount``; units of
measure (H-02-T07): ``entered_unit``, ``base_qty`` (computed), ``base_qty_residual`` and
``base_unit_price``, with ``entered_qty`` / ``unit_price_per_entered_unit`` naming ``quantity`` /
``unit_price``.

Concrete documents add their own number, status and the line's foreign key to the header
(``document = ForeignKey(<Header>, related_name="lines")``).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

ZERO = Decimal("0")


class TaxMode(models.TextChoices):
    EXCLUSIVE = "exclusive", _("Tax exclusive")
    INCLUSIVE = "inclusive", _("Tax inclusive")
    NO_TAX = "no_tax", _("No tax")


class DiscountType(models.TextChoices):
    NONE = "none", _("No discount")
    AMOUNT = "amount", _("Amount")
    PERCENT = "percent", _("Percent")


def _money(verbose: Any) -> Any:
    return models.DecimalField(verbose, max_digits=18, decimal_places=2, default=ZERO)


def _choices_q(field: str, choices: type[models.TextChoices]) -> models.Q:
    return models.Q(**{f"{field}__in": choices.values})


class DocumentBase(AuditedModel, OrgOwnedModel):
    """The header of a sales or purchase document (module docstring)."""

    contact = models.ForeignKey(
        "contacts.Contact", on_delete=models.PROTECT, related_name="+", verbose_name=_("contact")
    )
    date = models.DateField(_("date"))
    due_date = models.DateField(_("due date"), null=True, blank=True)
    terms = models.ForeignKey(
        "contacts.PaymentTerm",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("terms"),
    )
    reference = models.CharField(_("reference"), max_length=255, blank=True)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    #: R-02-T01: one unit of ``currency`` in the base currency (CAD), the rate on the document
    #: date (R-01 resolver) or the one typed on the document; 1 for a base-currency document.
    #: The ledger amounts of the posting are the document's amounts at this rate (R-02-T02).
    exchange_rate = models.DecimalField(
        _("exchange rate"),
        max_digits=20,
        decimal_places=10,
        default=Decimal("1"),
        db_default=Decimal("1"),
    )
    tax_mode = models.CharField(
        _("amounts are"), max_length=16, choices=TaxMode.choices, default=TaxMode.EXCLUSIVE
    )
    ship_to_country = models.CharField(_("ship-to country"), max_length=2, blank=True)
    ship_to_province = models.CharField(_("ship-to province"), max_length=2, blank=True)
    discount_type = models.CharField(
        _("discount"), max_length=8, choices=DiscountType.choices, default=DiscountType.NONE
    )
    discount_value = models.DecimalField(
        _("discount value"), max_digits=18, decimal_places=4, default=ZERO
    )
    subtotal = _money(_("subtotal"))
    discount_total = _money(_("discount"))
    tax_total = _money(_("tax"))
    total = _money(_("total"))
    version = models.PositiveIntegerField(_("version"), default=1)

    class Meta:
        abstract = True
        constraints: ClassVar[list[models.BaseConstraint]] = []

    @classmethod
    def header_constraints(cls, prefix: str) -> list[models.BaseConstraint]:
        """Check constraints a concrete header adds to its ``Meta.constraints`` (names must be
        unique per table, so each document passes its own prefix)."""
        return [
            models.CheckConstraint(
                condition=_choices_q("tax_mode", TaxMode), name=f"{prefix}_tax_mode_valid"
            ),
            models.CheckConstraint(
                condition=_choices_q("discount_type", DiscountType),
                name=f"{prefix}_discount_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0), name=f"{prefix}_discount_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(discount_type=DiscountType.PERCENT)
                | models.Q(discount_value__lte=100),
                name=f"{prefix}_discount_pct_max",
            ),
            models.CheckConstraint(
                condition=models.Q(due_date__isnull=True)
                | models.Q(due_date__gte=models.F("date")),
                name=f"{prefix}_due_after_date",
            ),
            models.CheckConstraint(
                condition=models.Q(exchange_rate__gt=0), name=f"{prefix}_exchange_rate_positive"
            ),
        ]


class DocumentLineBase(OrgOwnedModel):
    """A line of a sales or purchase document (module docstring)."""

    position = models.PositiveIntegerField(_("position"), default=0)
    item = models.ForeignKey(
        "items.Item",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("item"),
    )
    description = models.TextField(_("description"), blank=True)
    quantity = models.DecimalField(_("quantity"), max_digits=18, decimal_places=4, default=1)
    unit_price = models.DecimalField(_("unit price"), max_digits=18, decimal_places=4, default=ZERO)
    discount_type = models.CharField(
        _("line discount"), max_length=8, choices=DiscountType.choices, default=DiscountType.NONE
    )
    discount_value = models.DecimalField(
        _("line discount value"), max_digits=18, decimal_places=4, default=ZERO
    )
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("account"),
    )
    tax_code = models.ForeignKey(
        "tax.TaxCode",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("tax code"),
    )
    tax_overridden = models.BooleanField(_("tax changed from the default"), default=False)
    tracking = models.JSONField(_("tracking"), default=dict, blank=True)
    #: The project the line is for (J-01-T03), carried to its journal line on posting.
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("project"),
    )
    net = _money(_("net"))
    tax_amount = _money(_("tax"))
    amount = _money(_("amount"))
    #: Units of measure (H-02-T07). ``quantity`` and ``unit_price`` are what was entered — the
    #: quantity in ``entered_unit`` and the price per entered unit (aliases ``entered_qty`` and
    #: ``unit_price_per_entered_unit``), so the calculator, PDFs and postings are unchanged.
    #: ``base_qty`` is the quantity in the item's base unit and ``base_unit_price`` the price
    #: (or cost) per base unit — both computed by ``numo9.documents.lines.apply_units`` on save
    #: (H-02-T08), with the rounding residual of ``base_qty`` kept. Lines without an item have
    #: no base quantity.
    entered_unit = models.ForeignKey(
        "items.Unit",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("unit"),
    )
    base_qty = models.DecimalField(
        _("base quantity"), max_digits=18, decimal_places=6, null=True, blank=True
    )
    base_qty_residual = models.DecimalField(
        _("base quantity rounding"),
        max_digits=24,
        decimal_places=12,
        default=ZERO,
        db_default=ZERO,
    )
    base_unit_price = models.DecimalField(
        _("price per base unit"), max_digits=18, decimal_places=6, null=True, blank=True
    )

    class Meta:
        abstract = True
        ordering = ("position", "id")

    # ---- names of the H-02 card ---------------------------------------------------------------

    @property
    def entered_qty(self) -> Decimal:
        return self.quantity

    @entered_qty.setter
    def entered_qty(self, value: Decimal) -> None:
        self.quantity = value

    @property
    def unit_price_per_entered_unit(self) -> Decimal:
        return self.unit_price

    @unit_price_per_entered_unit.setter
    def unit_price_per_entered_unit(self, value: Decimal) -> None:
        self.unit_price = value

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Run the units hook (H-02-T08) before saving: base quantity, residual and price per
        base unit follow the item, entered unit, quantity and price."""
        from .lines import UNIT_INPUTS, UNIT_OUTPUTS, apply_units

        update_fields = kwargs.get("update_fields")
        if update_fields is None or UNIT_INPUTS & set(update_fields):
            apply_units(self)
            if update_fields is not None:
                kwargs["update_fields"] = list({*update_fields, *UNIT_OUTPUTS})
        super().save(*args, **kwargs)

    @classmethod
    def line_constraints(cls, prefix: str) -> list[models.BaseConstraint]:
        return [
            models.CheckConstraint(
                condition=_choices_q("discount_type", DiscountType),
                name=f"{prefix}_discount_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(discount_value__gte=0), name=f"{prefix}_discount_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(discount_type=DiscountType.PERCENT)
                | models.Q(discount_value__lte=100),
                name=f"{prefix}_discount_pct_max",
            ),
        ]


# ---- recurring documents (D-04-T05, shared with E-03-T02) -------------------------------------


class RecurringRunStatus(models.TextChoices):
    CREATED = "created", _("Created")
    SKIPPED = "skipped", _("Skipped")


class RecurringRunBase(OrgOwnedModel):
    """One occurrence of a recurring document (``numo9.documents.recurring``): the idempotency
    row. A concrete run adds ``template`` (the template, ``related_name="runs"``) and
    ``document`` (the invoice or bill it created, one-to-one) and the unique constraint on
    (template, occurrence date) from ``run_constraints`` — a tick that runs twice (two workers, a
    restart) inserts the row once, and only the insert that wins keeps its document.

    ``status`` — created, or skipped (``code`` / ``message`` say why: paused, ended, locked
    period, archived contact); a created run may carry a ``code`` too when the mode's next step
    was refused (the document then stays a draft, or approved but not sent)."""

    occurrence_date = models.DateField(_("occurrence date"))
    template_version = models.PositiveIntegerField(_("template version"))
    status = models.CharField(_("status"), max_length=10, choices=RecurringRunStatus.choices)
    code = models.CharField(_("reason code"), max_length=100, blank=True)
    message = models.TextField(_("reason"), blank=True)

    class Meta:
        abstract = True
        ordering = ("template", "-occurrence_date")

    @classmethod
    def run_constraints(cls, prefix: str) -> list[models.BaseConstraint]:
        return [
            models.UniqueConstraint(fields=["template", "occurrence_date"], name=f"{prefix}_once"),
            models.CheckConstraint(
                condition=_choices_q("status", RecurringRunStatus),
                name=f"{prefix}_status_valid",
            ),
            # A created run has its document; a skipped one has none.
            models.CheckConstraint(
                condition=models.Q(status=RecurringRunStatus.CREATED, document__isnull=False)
                | models.Q(status=RecurringRunStatus.SKIPPED, document__isnull=True),
                name=f"{prefix}_document_iff_created",
            ),
        ]


# ---- issued document language (X-02-T24) ----------------------------------------------------


class IssuedKind(models.TextChoices):
    INVOICE = "invoice", _("Invoice")
    QUOTE = "quote", _("Quote")
    CREDIT_NOTE = "credit_note", _("Credit note")
    PURCHASE_ORDER = "purchase_order", _("Purchase order")
    STATEMENT = "statement", _("Statement")


class IssuedSource(models.TextChoices):
    CONTACT = "contact", _("Contact's choice")
    QUEBEC = "quebec", _("Quebec contact")
    ORGANISATION = "organisation", _("Organisation's document language")
    DEFAULT = "default", _("Default (English)")
    ORIGINAL = "original", _("Same as the original issue")
    DOCUMENT = "document", _("Chosen for this document")
    REGENERATED = "regenerated", _("Regenerated in another language")


ISSUED_LANGUAGES = ("en-ca", "fr-ca")


class IssuedDocument(AuditedModel, OrgOwnedModel):
    """The language a document was issued in (X-02-T24, ADR-0021 "frozen at issue").

    One row per **rendition** of an issued document: ``kind`` and ``document_id`` (the
    document's public id; for statements the ``StatementSend``), ``revision`` (an invoice's
    revision number, 0 otherwise), ``rendition`` — 1 is the issue itself (its language is what
    every re-print uses), 2, 3… are "Regenerate in other language" copies, kept beside the
    original; ``language`` (+ ``secondary_language`` for a bilingual document) and ``source`` —
    why that language (the contact's choice, the Quebec rule, the organisation, regenerated).
    Amounts, numbers and dates never change between renditions; only the labels do.
    """

    kind = models.CharField(_("document kind"), max_length=20, choices=IssuedKind.choices)
    document_id = models.UUIDField(_("document"))
    revision = models.PositiveIntegerField(_("revision"), default=0)
    rendition = models.PositiveIntegerField(_("rendition"), default=1)
    language = models.CharField(_("language"), max_length=5)
    secondary_language = models.CharField(
        _("second language"), max_length=5, blank=True, default=""
    )
    source = models.CharField(_("why this language"), max_length=20, choices=IssuedSource.choices)

    class Meta:
        ordering = ("kind", "document_id", "revision", "rendition")
        verbose_name = _("issued document language")
        verbose_name_plural = _("issued document languages")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "kind", "document_id", "revision", "rendition"),
                name="documents_issued_rendition_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(language__in=ISSUED_LANGUAGES),
                name="documents_issued_language_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(secondary_language__in=("", *ISSUED_LANGUAGES))
                & ~models.Q(secondary_language=models.F("language")),
                name="documents_issued_secondary_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rendition__gte=1), name="documents_issued_rendition_positive"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("kind", "document_id"), name="documents_issued_doc_idx")
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.document_id} r{self.revision} #{self.rendition} {self.language}"

    @property
    def locales(self) -> Any:
        from numo9.i18n.documents import DocumentLocales

        return DocumentLocales(self.language, self.secondary_language or None, self.source)
