"""Bank accounts (F-01-T02): the banking profile of a ledger account.

A ``BankAccount`` is attached one-to-one to a ledger account (C-01) and says what kind of money it
holds — ``BankAccountType``: Chequing, Savings, Credit card, Line of credit, Loan, Cash / petty
cash or Clearing. It is usable the moment it exists: spend money, receive money and transfers post
to its ledger account (F-01-T05); there is no feed, import, reconciliation or plan gate.

- ``display_name`` — what people call it ("TD Business Chequing"), unique in the organisation
  (case-insensitive, among accounts not deleted);
- ``institution`` — the bank ("TD Canada Trust"); free text, picked from a Canadian list in the UI;
- ``currency`` — CAD by default; fixed once the account has transactions (F-01-T04; R-01 adds
  multi-currency);
- ``account_last4`` / ``transit_number`` / ``institution_number`` — stored encrypted
  (``EncryptedField``), shown masked (``masked_number`` → "•••• 4821"), never in the audit log;
- ``statement_balance`` / ``statement_balance_date`` — optional, beside the ledger balance (which is
  never edited: it is the ledger account's posted lines);
- ``is_reconciled_tracking`` — the organisation chose to reconcile this account (optional, never
  blocks anything); F-05 matches statement lines to ledger lines (``ReconciliationMatch``), with
  the ``reconciliation_*`` settings (opening reconciled balance and date, suggestion window);
- ``archived_at`` — archived accounts are hidden from pickers and kept in reports.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.db import models
from django.db.models import Deferrable
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.security.fields import EncryptedField
from numo9.tenancy.managers import OrgScopedManager
from numo9.tenancy.models import OrgOwnedModel

MONEY_DIGITS, MONEY_PLACES = 18, 2


class BankAccountType(models.TextChoices):
    CHEQUING = "chequing", _("Chequing")
    SAVINGS = "savings", _("Savings")
    CREDIT_CARD = "credit_card", _("Credit card")
    LINE_OF_CREDIT = "line_of_credit", _("Line of credit")
    LOAN = "loan", _("Loan")
    CASH = "cash", _("Cash / petty cash")
    CLEARING = "clearing", _("Clearing")


class BankAccountQuerySet(models.QuerySet["BankAccount"]):
    def pickable(self) -> BankAccountQuerySet:
        """Accounts a person can choose on a new transaction: not archived, not deleted
        (F-01-T04). Reports read every account, archived ones included."""
        return self.filter(archived_at__isnull=True, deleted_at__isnull=True)


#: Organisation-scoped (A-01-T04) with the bank-account queryset's helpers.
BankAccountManager = OrgScopedManager.from_queryset(BankAccountQuerySet)


class BankAccount(AuditedModel, OrgOwnedModel):
    objects: ClassVar[Any] = BankAccountManager()

    audit_masked: ClassVar[frozenset[str]] = frozenset(
        {"account_last4", "transit_number", "institution_number"}
    )

    gl_account = models.OneToOneField(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="bank_account",
        verbose_name=_("ledger account"),
    )
    type = models.CharField(_("account type"), max_length=20, choices=BankAccountType.choices)
    display_name = models.CharField(_("name"), max_length=120)
    institution = models.CharField(_("institution"), max_length=120, blank=True)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    account_last4 = EncryptedField(
        _("last 4 digits of the account number"), max_length=4, blank=True
    )
    transit_number = EncryptedField(_("transit number"), max_length=5, blank=True)
    institution_number = EncryptedField(_("institution number"), max_length=3, blank=True)
    statement_balance = models.DecimalField(
        _("statement balance"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    statement_balance_date = models.DateField(_("statement balance date"), null=True, blank=True)
    is_reconciled_tracking = models.BooleanField(
        _("reconciliation tracked"), default=False, db_default=False
    )
    #: Reconciliation settings (F-05-T03; used only when ``is_reconciled_tracking``): the
    #: balance already reconciled when reconciliation started mid-history, as of its date (lines
    #: dated on or before it count as reconciled by the opening balance), and how many days apart
    #: a statement line and a ledger line may be for a suggestion.
    reconciliation_opening_balance = models.DecimalField(
        _("opening reconciled balance"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        default=0,
        db_default=0,
    )
    reconciliation_opening_date = models.DateField(
        _("opening reconciled balance date"), null=True, blank=True
    )
    reconciliation_date_window = models.PositiveSmallIntegerField(
        _("suggestion date window (days)"), default=7, db_default=7
    )
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)
    #: The statement mapping last chosen for this account's CSV / XLSX files (F-02-T06).
    statement_mapping = models.ForeignKey(
        "banking.StatementMapping",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("statement mapping"),
    )

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"statement_mapping"})

    class Meta:
        ordering = ("display_name", "pk")
        verbose_name = _("bank account")
        verbose_name_plural = _("bank accounts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("display_name"),
                condition=models.Q(deleted_at__isnull=True),
                name="banking_account_name_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(type__in=BankAccountType.values),
                name="banking_account_type_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(display_name=""), name="banking_account_name_required"
            ),
            models.CheckConstraint(
                condition=models.Q(reconciliation_date_window__lte=60),
                name="banking_account_recon_window_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def masked_number(self) -> str:
        """``•••• 4821`` — the last 4 digits, masked; "" when not given."""
        return f"•••• {self.account_last4}" if self.account_last4 else ""

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None


# ---- spend money / receive money (F-01-T05) -----------------------------------------------------


class BankTransactionKind(models.TextChoices):
    SPEND = "spend", _("Spend money")
    RECEIVE = "receive", _("Receive money")


class TaxMode(models.TextChoices):
    """How the line amounts are read: before tax, including tax, or with no tax at all."""

    EXCLUSIVE = "exclusive", _("Tax exclusive")
    INCLUSIVE = "inclusive", _("Tax inclusive")
    NO_TAX = "no_tax", _("No tax")


class BankTransactionStatus(models.TextChoices):
    """``draft`` — written but not posted: a bank rule's suggested coding of a statement line,
    waiting for review (F-04-T07); it has no journal until it is posted."""

    DRAFT = "draft", _("Draft")
    POSTED = "posted", _("Posted")
    VOIDED = "voided", _("Voided")


class BankTransaction(AuditedModel, OrgOwnedModel):
    """Money spent from or received into a bank account, posted as one balanced journal.

    The header carries the totals (``subtotal`` before tax, ``tax_total``, ``total`` — the amount
    that left or reached the bank); the lines say where the money went. ``journal_entry`` is the
    posted journal (its ``source_type`` / ``source_id`` point back here); voiding reverses it."""

    kind = models.CharField(_("kind"), max_length=10, choices=BankTransactionKind.choices)
    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        related_name="transactions",
        verbose_name=_("bank account"),
    )
    date = models.DateField(_("date"))
    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bank_transactions",
        verbose_name=_("contact"),
    )
    reference = models.CharField(_("reference"), max_length=255, blank=True)
    tax_mode = models.CharField(
        _("amounts are"), max_length=10, choices=TaxMode.choices, default=TaxMode.EXCLUSIVE
    )
    subtotal = models.DecimalField(
        _("subtotal"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES
    )
    tax_total = models.DecimalField(_("tax"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    total = models.DecimalField(_("total"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=BankTransactionStatus.choices,
        default=BankTransactionStatus.POSTED,
    )
    journal_entry = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bank_transaction",
        verbose_name=_("journal"),
    )
    voided_at = models.DateTimeField(_("voided at"), null=True, blank=True)

    class Meta:
        ordering = ("-date", "-pk")
        verbose_name = _("bank transaction")
        verbose_name_plural = _("bank transactions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=BankTransactionKind.values),
                name="banking_txn_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(total=models.F("subtotal") + models.F("tax_total")),
                name="banking_txn_total_adds_up",
            ),
            models.CheckConstraint(condition=models.Q(total__gt=0), name="banking_txn_positive"),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["organisation", "bank_account", "date"], name="banking_txn_acct_idx"
            )
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.total} {self.date:%Y-%m-%d}"


class BankTransactionLine(OrgOwnedModel):
    """One line of a spend / receive: the account the money went to or came from."""

    transaction = models.ForeignKey(
        BankTransaction,
        on_delete=models.CASCADE,
        related_name="lines",
        verbose_name=_("bank transaction"),
    )
    line_no = models.PositiveSmallIntegerField(_("line"))
    description = models.CharField(_("description"), max_length=500, blank=True)
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="bank_transaction_lines",
        verbose_name=_("account"),
    )
    #: As entered (before or including tax, per the header's tax mode).
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    net = models.DecimalField(_("net"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    tax_amount = models.DecimalField(
        _("tax"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=0
    )
    tax_code = models.CharField(_("tax code"), max_length=60, blank=True)
    #: The tax portions: ``[{"role": "itc_receivable", "amount": "13.00", "recoverable": true}]``.
    taxes = models.JSONField(_("tax portions"), default=list, blank=True)

    class Meta:
        ordering = ("transaction", "line_no")
        verbose_name = _("bank transaction line")
        verbose_name_plural = _("bank transaction lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=["transaction", "line_no"], name="banking_txn_line_no")
        ]

    def __str__(self) -> str:
        return f"{self.line_no}: {self.net}"


# ---- statement import (F-02-T02) ----------------------------------------------------------------


class StatementImportStatus(models.TextChoices):
    """``pending`` (uploaded, not yet committed) → ``processing`` (a large file in a background job)
    → ``committed``; ``undone`` once the batch's lines are removed (F-02-T10); ``failed``."""

    PENDING = "pending", _("Pending")
    PROCESSING = "processing", _("Processing")
    COMMITTED = "committed", _("Committed")
    UNDONE = "undone", _("Undone")
    FAILED = "failed", _("Failed")


class StatementImport(AuditedModel, OrgOwnedModel):
    """One statement file imported into one bank account — the batch its lines belong to.

    ``file`` is the uploaded file (A-06 document store); ``source_name`` the statement source that
    read it (``file`` for uploads, W-02 adds Numo9's banking app); ``file_format`` what the parser
    found (``ofx``, ``qfx``, ``qbo``, ``csv``, ``xlsx``); ``mapping`` the column mapping used, as it
    was at import time, and ``statement_mapping`` the saved mapping it started from (F-02-T05).
    The counts are those of the commit:
    ``lines_total`` read from the file = ``lines_new`` + ``lines_duplicate`` + ``lines_error``."""

    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        related_name="statement_imports",
        verbose_name=_("bank account"),
    )
    file = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="statement_imports",
        verbose_name=_("file"),
    )
    file_name = models.CharField(_("file name"), max_length=255, blank=True)
    source_name = models.CharField(_("source"), max_length=40, default="file")
    file_format = models.CharField(_("format"), max_length=10, blank=True)
    mapping = models.JSONField(_("mapping"), default=dict, blank=True)
    statement_mapping = models.ForeignKey(
        "banking.StatementMapping",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="imports",
        verbose_name=_("saved mapping"),
    )
    status = models.CharField(
        _("status"),
        max_length=12,
        choices=StatementImportStatus.choices,
        default=StatementImportStatus.PENDING,
    )
    lines_total = models.PositiveIntegerField(_("lines read"), default=0)
    lines_new = models.PositiveIntegerField(_("new lines"), default=0)
    lines_duplicate = models.PositiveIntegerField(_("duplicate lines"), default=0)
    lines_error = models.PositiveIntegerField(_("lines with errors"), default=0)
    committed_at = models.DateTimeField(_("committed at"), null=True, blank=True)
    undone_at = models.DateTimeField(_("undone at"), null=True, blank=True)
    #: The statement's balances when the file gives them (F-02-T14: OFX ``LEDGERBAL``, or a
    #: running-balance column).
    opening_balance = models.DecimalField(
        _("opening balance"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    opening_balance_date = models.DateField(_("opening balance date"), null=True, blank=True)
    closing_balance = models.DecimalField(
        _("closing balance"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    closing_balance_date = models.DateField(_("closing balance date"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        verbose_name = _("statement import")
        verbose_name_plural = _("statement imports")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=StatementImportStatus.values),
                name="banking_import_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.file_name or self.source_name} → {self.bank_account_id}"

    @property
    def account_public_id(self) -> Any:
        """The bank account's public id (the ``bank-accounts/<id>/imports/<id>`` routes)."""
        return self.bank_account.public_id


class StatementLineStatus(models.TextChoices):
    """A statement line is not a ledger posting until it is coded (F-04, spend/receive) or matched
    to a ledger transaction (F-05); ``ignored`` lines are kept but never coded."""

    UNCODED = "uncoded", _("Uncoded")
    CODED = "coded", _("Coded")
    MATCHED = "matched", _("Matched")
    IGNORED = "ignored", _("Ignored")


class StatementLine(OrgOwnedModel):
    """One line of a bank statement, as the bank reported it.

    ``amount`` is signed from the account holder's side: positive = money in (deposit, card
    refund), negative = money out. ``fingerprint`` identifies the line across imports (F-02-T07:
    account + date + amount + normalised description + bank reference/FITID, plus a sequence for
    identical lines on the same day) and is unique per bank account, so the same file imported
    twice adds no line."""

    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        related_name="statement_lines",
        verbose_name=_("bank account"),
    )
    statement_import = models.ForeignKey(
        StatementImport,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="lines",
        verbose_name=_("import"),
    )
    date = models.DateField(_("date"))
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    description = models.CharField(_("description"), max_length=500, blank=True)
    payee = models.CharField(_("payee"), max_length=255, blank=True)
    reference = models.CharField(_("reference"), max_length=255, blank=True)
    fitid = models.CharField(_("bank transaction ID"), max_length=255, blank=True)
    fingerprint = models.CharField(_("fingerprint"), max_length=64)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=StatementLineStatus.choices,
        default=StatementLineStatus.UNCODED,
    )
    #: The spend / receive the line was coded into (F-04-T07): a draft while a rule's suggestion
    #: waits for review, posted once coded.
    bank_transaction = models.ForeignKey(
        BankTransaction,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="statement_lines",
        verbose_name=_("bank transaction"),
    )
    #: The bank rule that coded the line (every application is logged, F-04).
    applied_rule = models.ForeignKey(
        "banking.BankRule",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coded_lines",
        verbose_name=_("applied rule"),
    )
    #: Coded and posted by an auto-apply rule without review — can be reviewed and reverted.
    auto_coded = models.BooleanField(_("auto-coded"), default=False, db_default=False)
    #: Matched to ledger lines by an active reconciliation match (F-05-T02); the status is then
    #: Matched. Kept by the match service only.
    reconciled = models.BooleanField(_("reconciled"), default=False, db_default=False)

    class Meta:
        ordering = ("bank_account", "-date", "-pk")
        verbose_name = _("statement line")
        verbose_name_plural = _("statement lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["bank_account", "fingerprint"], name="banking_stmt_line_fingerprint"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=StatementLineStatus.values),
                name="banking_stmt_line_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(fingerprint=""), name="banking_stmt_line_fingerprint_required"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["organisation", "bank_account", "status", "date"],
                name="banking_stmt_line_status_idx",
            )
        ]

    def __str__(self) -> str:
        return f"{self.date:%Y-%m-%d} {self.amount} {self.description}"


# ---- statement mappings (F-02-T05) -------------------------------------------------------------


class StatementMapping(AuditedModel, OrgOwnedModel):
    """How an organisation's CSV / XLSX statements of one layout are read — a saved mapping.

    The fields are those of ``statements.layout.Layout``: ``columns`` (the role of each column by
    position: date, description, payee, reference, fitid, amount, debit, credit, balance,
    ignore), ``date_format``, ``sign`` (signed / inverted / debit_credit), ``has_header``,
    ``skip_rows`` and ``decimal_separator``. ``headers`` is the header row the mapping was made
    from (empty for files without a header): the auto-detection (F-02-T06) scores a new file's
    header against it.

    ``builtin_key`` marks the built-in layouts of the Canadian banks (``statements.mappings
    .BUILTIN``: RBC, TD, Scotiabank, BMO, CIBC, Desjardins, National Bank, Tangerine, a generic
    credit union and a generic layout), seeded into each organisation on first use and never
    edited — a person who changes the columns saves their own mapping. ``use_count`` /
    ``last_used_at`` are bumped by each import that uses it."""

    name = models.CharField(_("name"), max_length=120)
    institution = models.CharField(_("institution"), max_length=120, blank=True)
    builtin_key = models.CharField(_("built-in layout"), max_length=40, blank=True)
    headers = models.JSONField(_("header row"), default=list, blank=True)
    columns = models.JSONField(_("column roles"), default=list)
    date_format = models.CharField(_("date format"), max_length=20, default="YYYY-MM-DD")
    sign = models.CharField(_("sign convention"), max_length=20, default="signed")
    has_header = models.BooleanField(_("has a header row"), default=True)
    skip_rows = models.PositiveSmallIntegerField(_("rows to skip"), default=0)
    decimal_separator = models.CharField(_("decimal separator"), max_length=1, default=".")
    use_count = models.PositiveIntegerField(_("times used"), default=0)
    last_used_at = models.DateTimeField(_("last used"), null=True, blank=True)

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"use_count", "last_used_at"})

    class Meta:
        ordering = ("name", "pk")
        verbose_name = _("statement mapping")
        verbose_name_plural = _("statement mappings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="banking_stmt_mapping_name_unique",
            ),
            models.UniqueConstraint(
                fields=["organisation", "builtin_key"],
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(builtin_key=""),
                name="banking_stmt_mapping_builtin_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(sign__in=["signed", "inverted", "debit_credit"]),
                name="banking_stmt_mapping_sign_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(decimal_separator__in=[".", ","]),
                name="banking_stmt_mapping_decimal_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_builtin(self) -> bool:
        return bool(self.builtin_key)

    def layout(self) -> Any:
        """The mapping as a ``statements.layout.Layout``."""
        from .statements.layout import Layout

        return Layout.from_dict(
            {
                "columns": self.columns,
                "date_format": self.date_format,
                "sign": self.sign,
                "has_header": self.has_header,
                "skip_rows": self.skip_rows,
                "decimal_separator": self.decimal_separator,
            }
        )


# ---- bank rules (F-04-T02) ----------------------------------------------------------------------


class BankRuleType(models.TextChoices):
    """What a rule codes a line into: money out (spend), money in (receive), or a transfer to or
    from another bank account (either sign)."""

    SPEND = "spend", _("Spend money")
    RECEIVE = "receive", _("Receive money")
    TRANSFER = "transfer", _("Transfer")


class MatchMode(models.TextChoices):
    ALL = "all", _("All conditions")
    ANY = "any", _("Any condition")


class ContactStrategy(models.TextChoices):
    """``none`` — no contact; ``fixed`` — the rule's contact; ``match_payee`` — the contact whose
    name is the line's payee (no contact when none is found)."""

    NONE = "none", _("No contact")
    FIXED = "fixed", _("Set this contact")
    MATCH_PAYEE = "match_payee", _("Contact named like the payee")


class BankRule(AuditedModel, OrgOwnedModel):
    """An ordered, testable rule that codes statement lines (F-04).

    ``priority`` orders the rules of one type: 1 is evaluated first and the first match wins
    (F-04-T05). It is unique per organisation and type — **deferred** to the end of the
    transaction, so a reorder renumbers every rule at once (F-04-T09); a deleted rule gives its
    number up (``priority`` null). ``scope_accounts`` empty = every bank account.

    ``reference_template`` builds the transaction's reference from the line: ``{payee}``,
    ``{description}``, ``{reference}``, ``{date}``, ``{amount}``. ``auto_apply`` (off by default)
    posts the coding without review and flags the line *auto-coded*; otherwise the rule leaves a
    draft transaction to review. ``transfer_account`` is the other bank account of a transfer rule.
    ``applied_count`` / ``last_applied_at`` are the list's counters."""

    type = models.CharField(_("type"), max_length=10, choices=BankRuleType.choices)
    name = models.CharField(_("name"), max_length=120)
    match_mode = models.CharField(
        _("match"), max_length=3, choices=MatchMode.choices, default=MatchMode.ALL
    )
    priority = models.PositiveIntegerField(_("priority"), null=True, blank=True)
    scope_accounts = models.ManyToManyField(
        BankAccount, blank=True, related_name="bank_rules", verbose_name=_("bank accounts")
    )
    contact_strategy = models.CharField(
        _("contact"),
        max_length=12,
        choices=ContactStrategy.choices,
        default=ContactStrategy.NONE,
    )
    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bank_rules",
        verbose_name=_("contact"),
    )
    reference_template = models.CharField(_("reference"), max_length=255, blank=True)
    transfer_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="transfer_rules",
        verbose_name=_("transfer account"),
    )
    auto_apply = models.BooleanField(_("auto-apply"), default=False, db_default=False)
    active = models.BooleanField(_("active"), default=True, db_default=True)
    applied_count = models.PositiveIntegerField(_("times applied"), default=0, db_default=0)
    last_applied_at = models.DateTimeField(_("last applied"), null=True, blank=True)

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"applied_count", "last_applied_at"})

    class Meta:
        ordering = ("type", "priority", "pk")
        verbose_name = _("bank rule")
        verbose_name_plural = _("bank rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "type", "priority"],
                name="banking_rule_priority_unique",
                deferrable=Deferrable.DEFERRED,
            ),
            models.CheckConstraint(
                condition=models.Q(type__in=BankRuleType.values), name="banking_rule_type_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(match_mode__in=MatchMode.values),
                name="banking_rule_match_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(contact_strategy__in=ContactStrategy.values),
                name="banking_rule_contact_strategy_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(contact_strategy=ContactStrategy.FIXED)
                | models.Q(contact__isnull=False),
                name="banking_rule_fixed_contact_required",
            ),
            models.CheckConstraint(condition=~models.Q(name=""), name="banking_rule_name_required"),
        ]

    def __str__(self) -> str:
        return self.name


class ConditionField(models.TextChoices):
    PAYEE = "payee", _("Payee")
    DESCRIPTION = "description", _("Description")
    REFERENCE = "reference", _("Reference")
    ANY_TEXT = "any_text", _("Any text field")
    AMOUNT = "amount", _("Amount")


class ConditionOperator(models.TextChoices):
    EQUALS = "equals", _("equals")
    CONTAINS = "contains", _("contains")
    NOT_CONTAINS = "not_contains", _("does not contain")
    STARTS_WITH = "starts_with", _("starts with")
    ENDS_WITH = "ends_with", _("ends with")
    REGEX = "regex", _("matches the pattern")
    IS_BLANK = "is_blank", _("is blank")
    BETWEEN = "between", _("is between")
    GREATER_THAN = "gt", _("is greater than")
    LESS_THAN = "lt", _("is less than")


#: The operators each kind of field accepts (F-04-T04).
TEXT_OPERATORS: frozenset[str] = frozenset(
    {
        ConditionOperator.EQUALS,
        ConditionOperator.CONTAINS,
        ConditionOperator.NOT_CONTAINS,
        ConditionOperator.STARTS_WITH,
        ConditionOperator.ENDS_WITH,
        ConditionOperator.REGEX,
        ConditionOperator.IS_BLANK,
    }
)
AMOUNT_OPERATORS: frozenset[str] = frozenset(
    {
        ConditionOperator.EQUALS,
        ConditionOperator.BETWEEN,
        ConditionOperator.GREATER_THAN,
        ConditionOperator.LESS_THAN,
    }
)


class BankRuleCondition(OrgOwnedModel):
    """One condition of a rule: ``field`` ``operator`` ``value`` (and ``value_to``, the upper
    bound of *amount between*). Amount conditions compare the line's amount without its sign."""

    rule = models.ForeignKey(
        BankRule, on_delete=models.CASCADE, related_name="conditions", verbose_name=_("rule")
    )
    order = models.PositiveSmallIntegerField(_("order"), default=0)
    field = models.CharField(_("field"), max_length=12, choices=ConditionField.choices)
    operator = models.CharField(_("operator"), max_length=12, choices=ConditionOperator.choices)
    value = models.CharField(_("value"), max_length=500, blank=True)
    value_to = models.CharField(_("to"), max_length=40, blank=True)

    class Meta:
        ordering = ("rule", "order", "pk")
        verbose_name = _("bank rule condition")
        verbose_name_plural = _("bank rule conditions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(field__in=ConditionField.values),
                name="banking_rule_cond_field_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(operator__in=ConditionOperator.values),
                name="banking_rule_cond_operator_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.field} {self.operator} {self.value}"


class BankRuleAllocation(OrgOwnedModel):
    """Where a rule codes the money (F-04-T03): a ledger account, an optional tax code (the code's
    stable key, as on a bank-transaction line), a description, and **either** a fixed amount
    **or** a percentage of what remains after the fixed lines. The percentages of a rule total
    100 % when it has any (``validate_allocations``); rounding goes to the last percentage line
    (F-04-T06)."""

    rule = models.ForeignKey(
        BankRule, on_delete=models.CASCADE, related_name="allocations", verbose_name=_("rule")
    )
    order = models.PositiveSmallIntegerField(_("order"), default=0)
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        related_name="bank_rule_allocations",
        verbose_name=_("account"),
    )
    tax_code = models.CharField(_("tax code"), max_length=60, blank=True)
    description = models.CharField(_("description"), max_length=500, blank=True)
    fixed_amount = models.DecimalField(
        _("fixed amount"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    percent = models.DecimalField(
        _("percentage"), max_digits=7, decimal_places=4, null=True, blank=True
    )

    class Meta:
        ordering = ("rule", "order", "pk")
        verbose_name = _("bank rule allocation")
        verbose_name_plural = _("bank rule allocations")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(
                    models.Q(fixed_amount__isnull=False, percent__isnull=True, fixed_amount__gt=0)
                    | models.Q(
                        fixed_amount__isnull=True,
                        percent__isnull=False,
                        percent__gt=0,
                        percent__lte=100,
                    )
                ),
                name="banking_rule_alloc_fixed_or_percent",
            ),
        ]

    def __str__(self) -> str:
        share = f"{self.percent}%" if self.percent is not None else f"{self.fixed_amount}"
        return f"{self.account_id}: {share}"


class RuleApplicationMode(models.TextChoices):
    DRAFT = "draft", _("Suggested (draft to review)")
    AUTO = "auto", _("Auto-applied")


class BankRuleApplication(OrgOwnedModel):
    """The log of every rule application (F-04-T07): which rule coded which statement line into
    which transaction, as a draft or auto-applied, by whom and when; ``reverted_at`` once the
    coding was reverted (F-04-T15)."""

    rule = models.ForeignKey(
        BankRule, on_delete=models.PROTECT, related_name="applications", verbose_name=_("rule")
    )
    statement_line = models.ForeignKey(
        StatementLine,
        on_delete=models.PROTECT,
        related_name="rule_applications",
        verbose_name=_("statement line"),
    )
    bank_transaction = models.ForeignKey(
        BankTransaction,
        on_delete=models.PROTECT,
        related_name="rule_applications",
        verbose_name=_("bank transaction"),
    )
    mode = models.CharField(_("mode"), max_length=5, choices=RuleApplicationMode.choices)
    reverted_at = models.DateTimeField(_("reverted at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        verbose_name = _("bank rule application")
        verbose_name_plural = _("bank rule applications")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(mode__in=RuleApplicationMode.values),
                name="banking_rule_application_mode_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.rule_id} → {self.statement_line_id} ({self.mode})"


# ---- transfers (F-06-T02) -----------------------------------------------------------------------


class BankTransferStatus(models.TextChoices):
    POSTED = "posted", _("Posted")
    VOIDED = "voided", _("Voided")


class BankTransfer(AuditedModel, OrgOwnedModel):
    """Money moved from one bank, card, line-of-credit, loan or cash account to another (F-06).

    One transfer is **one** journal with two lines — Dr ``to_account`` / Cr ``from_account``, the
    ``amount`` — posted by ``numo9.banking.transfers`` (F-06-T03); ``journal_entry`` is that
    journal and voiding reverses it. ``clean()`` holds the rules (``transfer_problems``): two
    different accounts, an amount above zero, both accounts active, the same currency (Phase 1;
    cross-currency transfers arrive with R-02)."""

    from_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        related_name="transfers_out",
        verbose_name=_("from account"),
    )
    to_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        related_name="transfers_in",
        verbose_name=_("to account"),
    )
    date = models.DateField(_("date"))
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    reference = models.CharField(_("reference"), max_length=255, blank=True)
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=BankTransferStatus.choices,
        default=BankTransferStatus.POSTED,
    )
    journal_entry = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bank_transfer",
        verbose_name=_("journal"),
    )
    voided_at = models.DateTimeField(_("voided at"), null=True, blank=True)

    class Meta:
        ordering = ("-date", "-pk")
        verbose_name = _("bank transfer")
        verbose_name_plural = _("bank transfers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=~models.Q(from_account=models.F("to_account")),
                name="banking_transfer_distinct_accounts",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="banking_transfer_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=BankTransferStatus.values),
                name="banking_transfer_status_valid",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["organisation", "from_account", "date"], name="banking_transfer_from_idx"
            ),
            models.Index(
                fields=["organisation", "to_account", "date"], name="banking_transfer_to_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.from_account_id} → {self.to_account_id} {self.amount} {self.date:%Y-%m-%d}"

    def audit_label(self) -> str:
        """How the audit log names it (F-06-T09): "1,000.00 from TD Chequing to Petty Cash on
        2026-06-15" — the accounts by name, not by id."""
        from numo9.ledger.validation import format_amount

        return _("%(amount)s from %(from)s to %(to)s on %(date)s") % {
            "amount": format_amount(Decimal(str(self.amount))),
            "from": self.from_account.display_name,
            "to": self.to_account.display_name,
            "date": str(self.date),
        }

    def clean(self) -> None:
        from .transfers import check_transfer

        check_transfer(
            getattr(self, "from_account", None), getattr(self, "to_account", None), self.amount
        )


# ---- negative-balance controls (F-07-T01) -------------------------------------------------------


class CashControlAction(models.TextChoices):
    """What happens when a posting would take an account below zero."""

    ALLOW = "allow", _("Allow")
    WARN = "warn", _("Warn — a reason is required")
    BLOCK = "block", _("Block")


#: The bank-account types a negative-balance policy applies to: the asset ones. Credit cards,
#: lines of credit and loans are liabilities — a credit balance is what they are for.
CONTROLLED_TYPES: tuple[str, ...] = (
    BankAccountType.CHEQUING,
    BankAccountType.SAVINGS,
    BankAccountType.CASH,
    BankAccountType.CLEARING,
)


class CashControlPolicy(AuditedModel, OrgOwnedModel):
    """Per organisation and bank-account type (F-07-T01): what a posting that would take an
    account of that type below zero meets — for people who aren't advisers
    (``standard_action``) and for advisers (``adviser_action``; also anyone holding
    ``accounting.banking.allow_negative``).

    A missing row means the default (``numo9.banking.cash_controls.DEFAULTS``): Cash / petty
    cash BLOCK for non-advisers and WARN for advisers; Chequing, Savings and Clearing WARN —
    an overdraft is possible."""

    account_type = models.CharField(
        _("account type"), max_length=20, choices=BankAccountType.choices
    )
    standard_action = models.CharField(
        _("for everyone else"), max_length=10, choices=CashControlAction.choices
    )
    adviser_action = models.CharField(
        _("for advisers"), max_length=10, choices=CashControlAction.choices
    )

    class Meta:
        ordering = ("account_type",)
        verbose_name = _("negative-balance policy")
        verbose_name_plural = _("negative-balance policies")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "account_type"], name="banking_cash_policy_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(account_type__in=CONTROLLED_TYPES),
                name="banking_cash_policy_asset_type",
            ),
            models.CheckConstraint(
                condition=models.Q(standard_action__in=CashControlAction.values)
                & models.Q(adviser_action__in=CashControlAction.values),
                name="banking_cash_policy_action_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.account_type}: {self.standard_action}/{self.adviser_action}"


# ---- optional reconciliation (F-05-T02) ---------------------------------------------------------


class ReconciliationMatchKind(models.TextChoices):
    """How many statement lines meet how many ledger lines: one statement line to one ledger line,
    one statement line to several (a deposit paying 3 invoices, a split), or several statement
    lines to one ledger line. Many-to-many is never allowed."""

    ONE_TO_ONE = "one_to_one", _("One to one")
    ONE_TO_MANY = "one_to_many", _("One to many")
    MANY_TO_ONE = "many_to_one", _("Many to one")


class ReconciliationSource(models.TextChoices):
    """Which reconcile action made the match (F-05-T05 to T08)."""

    MATCH = "match", _("Matched")
    FIND = "find", _("Find & match")
    SPLIT = "split", _("Split")
    CREATE = "create", _("Created from the line")


class ReconciliationMatch(AuditedModel, OrgOwnedModel):
    """Statement lines matched to ledger lines of the same bank account (F-05-T02).

    ``statement_lines`` are the bank's side (``ReconciliationStatementItem``); the ledger side is
    ``ledger_items`` (``ReconciliationLedgerItem``): journal lines posted to the bank account's
    ledger account. Journal lines have a composite primary key (ADR-0003), so the ledger side is
    an explicit item table (entry + line id) rather than a Django ``ManyToManyField``;
    ``ledger_lines`` returns them as ``JournalLine`` rows.

    Both sides total ``total`` to the cent (the match service checks it). ``date`` is the latest
    statement line's date: the report counts the match as reconciled from that date.
    ``reversed_at`` / ``reversed_by`` / ``reason`` are set when it is unreconciled (F-05-T09):
    the row is kept, its items are marked inactive.

    **One active match per statement line, one per ledger line** — database constraints on the
    items (``active`` repeats "the match is not reversed" so a partial unique index can hold it).
    """

    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        related_name="reconciliation_matches",
        verbose_name=_("bank account"),
    )
    kind = models.CharField(_("kind"), max_length=12, choices=ReconciliationMatchKind.choices)
    source = models.CharField(
        _("made by"),
        max_length=8,
        choices=ReconciliationSource.choices,
        default=ReconciliationSource.MATCH,
    )
    statement_lines = models.ManyToManyField(
        StatementLine,
        through="banking.ReconciliationStatementItem",
        related_name="reconciliation_matches",
        verbose_name=_("statement lines"),
    )
    total = models.DecimalField(_("total"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    date = models.DateField(_("date"))
    matched_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("matched by"),
    )
    matched_at = models.DateTimeField(_("matched at"), auto_now_add=True)
    reversed_at = models.DateTimeField(_("unreconciled at"), null=True, blank=True)
    reversed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("unreconciled by"),
    )
    reason = models.TextField(_("reason for unreconciling"), blank=True)

    class Meta:
        ordering = ("-date", "-pk")
        verbose_name = _("reconciliation match")
        verbose_name_plural = _("reconciliation matches")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=ReconciliationMatchKind.values),
                name="banking_recon_match_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=ReconciliationSource.values),
                name="banking_recon_match_source_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(reversed_at__isnull=True) | ~models.Q(reason=""),
                name="banking_recon_match_reason_required",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["organisation", "bank_account", "date"], name="banking_recon_match_idx"
            )
        ]

    def __str__(self) -> str:
        return f"{self.bank_account_id} {self.total} {self.date:%Y-%m-%d}"

    @property
    def is_active(self) -> bool:
        return self.reversed_at is None

    @property
    def ledger_lines(self) -> Any:
        """The matched journal lines (``JournalLine`` queryset)."""
        from numo9.ledger.models import JournalLine

        return JournalLine.objects.filter(
            organisation_id=self.organisation_id,
            id__in=self.ledger_items.values_list("line_id", flat=True),
        )


class ReconciliationStatementItem(OrgOwnedModel):
    """One statement line of a match. ``active`` is False once the match is unreconciled; a
    statement line has at most one active item (``banking_recon_stmt_line_once``)."""

    match = models.ForeignKey(
        ReconciliationMatch,
        on_delete=models.CASCADE,
        related_name="statement_items",
        verbose_name=_("match"),
    )
    statement_line = models.ForeignKey(
        StatementLine,
        on_delete=models.PROTECT,
        related_name="reconciliation_items",
        verbose_name=_("statement line"),
    )
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    active = models.BooleanField(_("active"), default=True, db_default=True)

    class Meta:
        ordering = ("match", "pk")
        verbose_name = _("reconciled statement line")
        verbose_name_plural = _("reconciled statement lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["statement_line"],
                condition=models.Q(active=True),
                name="banking_recon_stmt_line_once",
            ),
            models.UniqueConstraint(
                fields=["match", "statement_line"], name="banking_recon_stmt_item_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.match_id} ← line {self.statement_line_id}"


class ReconciliationLedgerItem(OrgOwnedModel):
    """One journal line of a match: ``entry`` + ``line_id`` (the line's id; ``line_no`` for
    people) and its signed ``amount`` (debit − credit: money in is positive, like a statement
    line). A journal line has at most one active item (``banking_recon_ledger_line_once``)."""

    match = models.ForeignKey(
        ReconciliationMatch,
        on_delete=models.CASCADE,
        related_name="ledger_items",
        verbose_name=_("match"),
    )
    entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        related_name="reconciliation_items",
        verbose_name=_("journal"),
    )
    line_id = models.BigIntegerField(_("journal line ID"))
    line_no = models.PositiveSmallIntegerField(_("line"))
    amount = models.DecimalField(_("amount"), max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES)
    active = models.BooleanField(_("active"), default=True, db_default=True)

    class Meta:
        ordering = ("match", "pk")
        verbose_name = _("reconciled journal line")
        verbose_name_plural = _("reconciled journal lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "line_id"],
                condition=models.Q(active=True),
                name="banking_recon_ledger_line_once",
            ),
            models.UniqueConstraint(
                fields=["match", "line_id"], name="banking_recon_ledger_item_unique"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["organisation", "entry"], name="banking_recon_ledger_entry_idx")
        ]

    def __str__(self) -> str:
        return f"{self.match_id} → {self.entry_id}/{self.line_no}"
