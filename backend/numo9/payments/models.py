"""Online-payment records (P-01, ADR-0020).

``PaymentGatewayAccount`` (P-01-T03) — the Stripe Connect account through which one owner — an
**organisation** (its customers pay its invoices, P-02) or a **practice** (its client
organisations buy its services, P-03) — accepts payments. Exactly one owner per row (database
check). **One active account per owner**: partial unique constraints on the organisation and on
the practice among rows not disconnected, so a second "connect" can never create a second live
account; disconnecting (``disconnected_at``) frees the slot and keeps the row (history, payouts
already posted point to it).

It is a platform record (listed in ``tenancy.checks.PLATFORM_MODELS``): a practice's account
belongs to no organisation, so it can't be an ``OrgOwnedModel``. It is read and written only through
``numo9.payments`` services, which always resolve it from the request's organisation or practice;
the API never takes its id.

The row mirrors what Stripe says about the account (``charges_enabled``, ``payouts_enabled``,
``details_submitted``, ``requirements`` — Stripe's ``currently_due`` / ``eventually_due`` /
``past_due`` / ``disabled_reason`` / ``current_deadline`` — and ``capabilities``), refreshed by the
``account.updated`` / ``capability.updated`` webhooks (P-01-T07) and the background check
(P-01-T12), so status screens read local data and never call Stripe while rendering (gap 5).
``status`` is derived from those fields (``derive_status``). ``methods_enabled`` are the methods the
owner turned on (``card``, ``wallets`` — Apple Pay / Google Pay ride on cards — and
``acss_debit``, Canadian PAD). The accounting mapping (organisations only): the Stripe clearing
bank account (F-01 type Clearing), the processing-fee expense account and the bank account payouts
arrive in (P-01-T08, T09).
"""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.security.fields import EncryptedField
from numo9.tenancy.models import OrgOwnedModel, PracticeOwnedModel


class GatewayProvider(models.TextChoices):
    STRIPE = "stripe", _("Stripe")


class GatewayTopology(models.TextChoices):
    """ADR-0020: Express accounts created and onboarded by Numo9 (default); Standard accounts
    connected by OAuth (an organisation that already runs its own Stripe account)."""

    EXPRESS = "express", _("Express (onboarded in Numo9)")
    STANDARD = "standard", _("Standard (existing Stripe account)")


class GatewayMode(models.TextChoices):
    TEST = "test", _("Test")
    LIVE = "live", _("Live")


class GatewayStatus(models.TextChoices):
    """``onboarding`` — created, Stripe still needs details (or hasn't enabled charges yet);
    ``active`` — charges and payouts enabled, nothing past due; ``restricted`` — Stripe paused
    charges or payouts, or requirements are past due; ``rejected`` — Stripe refused the account;
    ``disconnected`` — the owner disconnected it (the row is kept)."""

    ONBOARDING = "onboarding", _("Onboarding")
    ACTIVE = "active", _("Active")
    RESTRICTED = "restricted", _("Restricted")
    REJECTED = "rejected", _("Rejected")
    DISCONNECTED = "disconnected", _("Disconnected")


class PaymentMethod(models.TextChoices):
    CARD = "card", _("Cards")
    WALLETS = "wallets", _("Apple Pay / Google Pay")
    ACSS_DEBIT = "acss_debit", _("Pre-authorized debit (PAD)")


DEFAULT_METHODS: tuple[str, ...] = (PaymentMethod.CARD, PaymentMethod.WALLETS)


def default_methods() -> list[str]:
    return list(DEFAULT_METHODS)


class PaymentGatewayAccount(models.Model):
    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    organisation = models.ForeignKey(
        "tenancy.Organisation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("organisation"),
    )
    practice = models.ForeignKey(
        "tenancy.Practice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("practice"),
    )
    provider = models.CharField(
        _("provider"),
        max_length=16,
        choices=GatewayProvider.choices,
        default=GatewayProvider.STRIPE,
    )
    topology = models.CharField(
        _("account type"),
        max_length=16,
        choices=GatewayTopology.choices,
        default=GatewayTopology.EXPRESS,
    )
    stripe_account_id = models.CharField(_("Stripe account"), max_length=64, blank=True)
    mode = models.CharField(
        _("mode"), max_length=8, choices=GatewayMode.choices, default=GatewayMode.TEST
    )
    status = models.CharField(
        _("status"),
        max_length=16,
        choices=GatewayStatus.choices,
        default=GatewayStatus.ONBOARDING,
    )
    charges_enabled = models.BooleanField(_("charges enabled"), default=False)
    payouts_enabled = models.BooleanField(_("payouts enabled"), default=False)
    details_submitted = models.BooleanField(_("details submitted"), default=False)
    requirements = models.JSONField(_("requirements"), default=dict, blank=True)
    capabilities = models.JSONField(_("capabilities"), default=dict, blank=True)
    methods_enabled = models.JSONField(_("payment methods"), default=default_methods, blank=True)
    country = models.CharField(_("country"), max_length=2, default="CA")
    default_currency = models.CharField(_("settlement currency"), max_length=3, default="CAD")
    clearing_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Stripe clearing account"),
    )
    fee_account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("processing fees account"),
    )
    payout_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("payouts bank account"),
    )
    #: A Standard account's own secret key (P-01-T05) — encrypted at rest, never logged or
    #: answered; empty for Express accounts (Numo9 acts with the platform key).
    secret_key = EncryptedField(_("account secret key"), max_length=255, blank=True)
    status_synced_at = models.DateTimeField(_("status refreshed at"), null=True, blank=True)
    #: Stripe ``created`` time of the last account event applied: an older event delivered late
    #: never overwrites a newer state (P-01-T07).
    account_event_at = models.DateTimeField(_("last account event at"), null=True, blank=True)
    #: Background check (P-01-T12): when Stripe was last asked, since when it hasn't answered (null
    #: = reachable), why, and the incident reference shown to people and support.
    last_ping_at = models.DateTimeField(_("last checked at"), null=True, blank=True)
    unreachable_since = models.DateTimeField(_("unreachable since"), null=True, blank=True)
    unreachable_reason = models.CharField(_("why unreachable"), max_length=255, blank=True)
    incident_id = models.CharField(_("incident reference"), max_length=16, blank=True)
    restricted_notified_at = models.DateTimeField(
        _("restriction notified at"), null=True, blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("connected by"),
    )
    created_at = models.DateTimeField(_("connected at"), default=timezone.now)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    disconnected_at = models.DateTimeField(_("disconnected at"), null=True, blank=True)
    disconnected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("disconnected by"),
    )

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("payment gateway account")
        verbose_name_plural = _("payment gateway accounts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(
                    models.Q(organisation__isnull=False, practice__isnull=True)
                    | models.Q(organisation__isnull=True, practice__isnull=False)
                ),
                name="payments_gateway_one_owner",
            ),
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(organisation__isnull=False, disconnected_at__isnull=True),
                name="payments_gateway_one_active_org",
            ),
            models.UniqueConstraint(
                fields=("practice",),
                condition=models.Q(practice__isnull=False, disconnected_at__isnull=True),
                name="payments_gateway_one_active_practice",
            ),
            models.UniqueConstraint(
                fields=("stripe_account_id",),
                condition=~models.Q(stripe_account_id="") & models.Q(disconnected_at__isnull=True),
                name="payments_gateway_account_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(stripe_account_id="")
                | models.Q(stripe_account_id__startswith="acct_"),
                name="payments_gateway_account_format",
            ),
            models.CheckConstraint(
                condition=models.Q(mode__in=GatewayMode.values), name="payments_gateway_mode_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=GatewayStatus.values),
                name="payments_gateway_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(topology__in=GatewayTopology.values),
                name="payments_gateway_topology_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(disconnected_at__isnull=True)
                    & ~models.Q(status=GatewayStatus.DISCONNECTED)
                )
                | models.Q(disconnected_at__isnull=False, status=GatewayStatus.DISCONNECTED),
                name="payments_gateway_disconnected_status",
            ),
        ]

    def __str__(self) -> str:
        return self.stripe_account_id or f"gateway {self.public_id}"

    @property
    def owner(self) -> Any:
        return self.organisation if self.organisation_id else self.practice

    @property
    def owner_kind(self) -> str:
        return "organisation" if self.organisation_id else "practice"

    @property
    def is_active(self) -> bool:
        return self.disconnected_at is None

    @property
    def masked_account(self) -> str:
        """``acct_…8XYZ`` — enough to recognise it, never the whole id on screen."""
        value = self.stripe_account_id
        return f"acct_…{value[-4:]}" if len(value) > 9 else value

    @property
    def currently_due(self) -> list[str]:
        return [str(code) for code in (self.requirements or {}).get("currently_due") or []]

    @property
    def past_due(self) -> list[str]:
        return [str(code) for code in (self.requirements or {}).get("past_due") or []]


#: Stripe's ``disabled_reason`` values that mean "Stripe is still checking": still onboarding.
VERIFYING_REASONS: frozenset[str] = frozenset({"requirements.pending_verification", "under_review"})


def derive_status(account: PaymentGatewayAccount) -> str:
    """The status the Stripe fields mean (model docstring)."""
    if account.disconnected_at is not None:
        return GatewayStatus.DISCONNECTED
    requirements = account.requirements or {}
    reason = str(requirements.get("disabled_reason") or "")
    if reason.startswith("rejected"):
        return GatewayStatus.REJECTED
    if account.charges_enabled and account.payouts_enabled and not account.past_due and not reason:
        return GatewayStatus.ACTIVE
    if reason in VERIFYING_REASONS and not account.past_due:
        return GatewayStatus.ONBOARDING
    if account.details_submitted and (
        account.past_due or reason or not (account.charges_enabled and account.payouts_enabled)
    ):
        return GatewayStatus.RESTRICTED
    return GatewayStatus.ONBOARDING


class ConnectEvent(models.Model):
    """A webhook event from a connected account (P-01-T06), kept once.

    The Connect endpoint's own ``StripeEvent`` table (ADR-0020: separate from U-04's
    ``billing.StripeEvent`` so a connected account's event never reaches the subscription
    handlers). ``event_id`` (``evt_…``) is unique: a replayed or re-delivered event is recognised
    and never processed twice. ``account`` is the connected account it happened on and
    ``gateway`` the Numo9 account it was matched to (empty when Numo9 doesn't know the account —
    stored all the same, never processed against anyone). ``processed_at`` / ``attempts`` /
    ``error`` record processing. A platform record: a practice's events belong to no organisation.
    """

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    event_id = models.CharField(_("Stripe event"), max_length=255, unique=True)
    type = models.CharField(_("event type"), max_length=100)
    account = models.CharField(_("Stripe account"), max_length=64, blank=True)
    payload = models.JSONField(_("payload"))
    stripe_created = models.DateTimeField(_("created at Stripe"))
    livemode = models.BooleanField(_("live mode"), default=False)
    gateway = models.ForeignKey(
        PaymentGatewayAccount,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="events",
        verbose_name=_("gateway account"),
    )
    received_at = models.DateTimeField(_("received at"), default=timezone.now)
    processed_at = models.DateTimeField(_("processed at"), null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(_("attempts"), default=0)
    error = models.TextField(_("last error"), blank=True)

    class Meta:
        ordering = ("-stripe_created", "-id")
        verbose_name = _("Connect event")
        verbose_name_plural = _("Connect events")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(event_id__startswith="evt_"),
                name="payments_event_id_format",
            ),
            models.CheckConstraint(condition=~models.Q(type=""), name="payments_event_type"),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("processed_at",),
                condition=models.Q(processed_at__isnull=True),
                name="payments_event_unprocessed",
            ),
            models.Index(fields=("gateway", "received_at"), name="payments_event_gateway"),
        ]

    def __str__(self) -> str:
        return f"{self.event_id} {self.type}"

    @property
    def data_object(self) -> dict[str, Any]:
        """The event's ``data.object`` (the Stripe object the event is about)."""
        data = (self.payload or {}).get("data") or {}
        obj = data.get("object") or {}
        return obj if isinstance(obj, dict) else {}


class PayoutStatus(models.TextChoices):
    PAID = "paid", _("Paid out")
    FAILED = "failed", _("Failed")
    CANCELED = "canceled", _("Cancelled")


class StripePayout(OrgOwnedModel):
    """A Stripe payout of an organisation's connected account to its bank (P-01-T09).

    One row per Stripe payout (``payout_id`` unique), made from the ``payout.paid`` event and the
    payout's balance transactions: ``gross`` = what the payout clears from Stripe Clearing (charges
    less refunds), ``fees`` = Stripe's fees on them, ``amount`` = what reached the bank (gross −
    fees). ``journal_entry`` is the posting (Dr payouts bank / Dr processing fees / Cr Stripe
    Clearing); empty while ``problem`` says why it can't post yet (``payout_account_missing``: the
    owner hasn't chosen the payouts bank account — it posts when they do). A payout that fails
    after it was posted (``payout.failed``) is reversed (``reversal_entry``). Amounts are in
    ``currency`` (the settlement currency, CAD).
    """

    gateway = models.ForeignKey(
        PaymentGatewayAccount,
        on_delete=models.PROTECT,
        related_name="payouts",
        verbose_name=_("gateway account"),
    )
    payout_id = models.CharField(_("Stripe payout"), max_length=64, unique=True)
    status = models.CharField(
        _("status"), max_length=10, choices=PayoutStatus.choices, default=PayoutStatus.PAID
    )
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    amount = models.DecimalField(_("amount paid out"), max_digits=18, decimal_places=2)
    gross = models.DecimalField(_("cleared from Stripe"), max_digits=18, decimal_places=2)
    fees = models.DecimalField(_("Stripe fees"), max_digits=18, decimal_places=2, default=0)
    fx_difference = models.DecimalField(
        _("exchange difference"), max_digits=18, decimal_places=2, default=0
    )
    arrival_date = models.DateField(_("arrival date"))
    transactions = models.JSONField(_("balance transactions"), default=list, blank=True)
    bank_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("paid into"),
    )
    journal_entry = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    reversal_entry = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal journal"),
    )
    problem = models.CharField(_("why it isn't posted"), max_length=40, blank=True)
    stripe_created = models.DateTimeField(_("created at Stripe"), null=True, blank=True)

    class Meta:
        ordering = ("-arrival_date", "-id")
        verbose_name = _("Stripe payout")
        verbose_name_plural = _("Stripe payouts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(payout_id__startswith="po_"), name="payments_payout_id_format"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PayoutStatus.values),
                name="payments_payout_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(amount=models.F("gross") - models.F("fees")),
                name="payments_payout_amount_is_gross_less_fees",
            ),
        ]

    def __str__(self) -> str:
        return self.payout_id


class InvoicePayLink(OrgOwnedModel):
    """A public pay link of an invoice (P-02-T02): ``/pay/<token>``, no sign-in.

    The link belongs to the **invoice chain** (the ``Invoice`` row: 101, 101-1, 101-2 are its
    revisions) — it always pays the **current** revision's balance, whatever revision was current
    when it was made (``revision``: shown as "updated to 101-1" when it differs, P-02-T03). Only a
    **hash** of the token is stored (``token_hash`` = SHA-256 hex of the random URL token, ≥ 256
    bits): the database never holds a usable link, and a link is looked up by hash only
    (``paylinks.find_link``); ``token_hint`` keeps the last 4 characters for the organisation's
    screen. Revocable (``revoked_at``), optional expiry (``expires_at``), partial payments allowed
    or not (``allow_partial``), views counted.

    ``is_chain`` (D-08-T02) marks the invoice's **chain link** — the one link created on approval
    and printed / emailed on every channel (``numo9.payments.chain``): at most one active per
    invoice (partial unique constraint), never replaced on revision. Its token is derived from the
    row's public id with a keyed HMAC of the server secret, so the URL can be rebuilt for the next
    email or PDF while the database still holds only its hash.

    Looked up without an active organisation (the payer isn't signed in), like the quote links
    (D-02): no row-level-security policy on this table; it holds no amounts or personal data.
    """

    invoice = models.ForeignKey(
        "sales.Invoice",
        on_delete=models.PROTECT,
        related_name="pay_links",
        verbose_name=_("invoice"),
    )
    revision = models.ForeignKey(
        "sales.InvoiceRevision",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("revision when issued"),
    )
    token_hash = models.CharField(_("token hash"), max_length=64, unique=True, editable=False)
    token_hint = models.CharField(_("token ends with"), max_length=8, blank=True)
    expires_at = models.DateTimeField(_("expires at"), null=True, blank=True)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    allow_partial = models.BooleanField(_("partial payments allowed"), default=False)
    is_chain = models.BooleanField(_("chain link"), default=False)
    views = models.PositiveIntegerField(_("views"), default=0)
    last_viewed_at = models.DateTimeField(_("last viewed at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("invoice pay link")
        verbose_name_plural = _("invoice pay links")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(token_hash__regex=r"^[0-9a-f]{64}$"),  # noqa: S106
                name="payments_paylink_hash_format",
            ),
            models.UniqueConstraint(
                fields=("invoice",),
                condition=models.Q(is_chain=True, revoked_at__isnull=True, deleted_at__isnull=True),
                name="payments_paylink_one_chain",
            ),
        ]

    def __str__(self) -> str:
        return f"pay link …{self.token_hint}"

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def invoice_public_id(self) -> Any:
        return self.invoice.public_id

    def is_expired(self, now: Any = None) -> bool:
        return self.expires_at is not None and self.expires_at <= (now or timezone.now())


class StatementPayLink(OrgOwnedModel):
    """A contact's statement pay link (D-08-T07): ``/pay/statement/<token>`` pays the contact's
    open invoices in ``currency``, **oldest due first** (``numo9.payments.statement_links``).

    Like an invoice's chain link (``InvoicePayLink.is_chain``): only the token's SHA-256 is stored
    and the token is derived from the row's public id with a keyed HMAC of the server secret, so
    every statement email prints the same URL. At most one active link per (contact, currency).
    """

    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("contact"),
    )
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    token_hash = models.CharField(_("token hash"), max_length=64, unique=True, editable=False)
    token_hint = models.CharField(_("token ends with"), max_length=8, blank=True)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    views = models.PositiveIntegerField(_("views"), default=0)
    last_viewed_at = models.DateTimeField(_("last viewed at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("statement pay link")
        verbose_name_plural = _("statement pay links")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(token_hash__regex=r"^[0-9a-f]{64}$"),  # noqa: S106
                name="payments_statementlink_hash_format",
            ),
            models.UniqueConstraint(
                fields=("contact", "currency"),
                condition=models.Q(revoked_at__isnull=True, deleted_at__isnull=True),
                name="payments_statementlink_one_active",
            ),
        ]

    def __str__(self) -> str:
        return f"statement pay link …{self.token_hint}"

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None


class OnlinePaymentStatus(models.TextChoices):
    REQUIRES_PAYMENT = "requires_payment", _("Waiting for the payer")
    PROCESSING = "processing", _("Payment pending")
    SUCCEEDED = "succeeded", _("Succeeded")
    FAILED = "failed", _("Failed")
    CANCELED = "canceled", _("Cancelled")
    REFUNDED = "refunded", _("Refunded")
    DISPUTED = "disputed", _("Disputed")


class OnlinePayment(OrgOwnedModel):
    """One online payment attempt of an invoice (P-02-T04): a Stripe PaymentIntent on the
    organisation's connected account (direct charge).

    ``revision`` is the invoice revision the intent was created for and ``balance_snapshot`` its
    balance then: one intent per (revision, balance) — ``idempotency_key``
    ``<org>:<revision>:<balance hash>`` is unique, so asking again for the same revision and balance
    returns the same intent (P-02-T05). ``payment_intent_id`` (``pi_…``) is unique. ``status``
    follows Stripe (``requires_payment`` → ``processing`` (PAD) → ``succeeded`` / ``failed``;
    ``canceled`` when the invoice changed during checkout, P-02-T06; ``refunded`` / ``disputed``
    P-05). ``d05_payment`` is the customer payment posted when it succeeded (D-05: Dr Stripe
    Clearing / Cr AR, allocated to the current revision) — at most once (P-02-T07);
    ``clearing_amount`` the CAD it put in Stripe Clearing (FX, P-02-T09).
    """

    gateway = models.ForeignKey(
        PaymentGatewayAccount,
        on_delete=models.PROTECT,
        related_name="online_payments",
        verbose_name=_("gateway account"),
    )
    invoice = models.ForeignKey(
        "sales.Invoice",
        on_delete=models.PROTECT,
        related_name="online_payments",
        verbose_name=_("invoice"),
    )
    revision = models.ForeignKey(
        "sales.InvoiceRevision",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("revision"),
    )
    pay_link = models.ForeignKey(
        InvoicePayLink,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments",
        verbose_name=_("pay link"),
    )
    #: D-08-T07: a payment of a statement link pays the contact's open invoices oldest due first;
    #: ``invoice`` / ``revision`` are then the oldest open invoice when the intent was made, and
    #: ``statement_items`` the (invoice, revision, balance) snapshot the confirm check compares.
    statement_link = models.ForeignKey(
        StatementPayLink,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments",
        verbose_name=_("statement pay link"),
    )
    statement_items = models.JSONField(_("statement items"), default=list, blank=True)
    #: P-04-T07: an automatic collection charges the mandate on file (off-session).
    mandate = models.ForeignKey(
        "payments.PaymentMandate",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments",
        verbose_name=_("payment mandate"),
    )
    payment_intent_id = models.CharField(_("Stripe payment intent"), max_length=64, unique=True)
    idempotency_key = models.CharField(_("idempotency key"), max_length=128, unique=True)
    amount = models.DecimalField(_("amount"), max_digits=18, decimal_places=2)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    balance_snapshot = models.DecimalField(
        _("balance when created"), max_digits=18, decimal_places=2
    )
    method = models.CharField(_("payment method"), max_length=20, blank=True)
    method_detail = models.CharField(_("method shown"), max_length=40, blank=True)
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=OnlinePaymentStatus.choices,
        default=OnlinePaymentStatus.REQUIRES_PAYMENT,
    )
    failure_message = models.CharField(_("why it failed"), max_length=255, blank=True)
    d05_payment = models.OneToOneField(
        "sales.CustomerPayment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="online_payment",
        verbose_name=_("customer payment"),
    )
    clearing_amount = models.DecimalField(
        _("amount in Stripe Clearing (CAD)"),
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    #: The charge and its balance transaction at Stripe (P-02-T09): the payout's transactions are
    #: matched to the payment by it (what the payment put in Stripe Clearing, in CAD).
    charge_id = models.CharField(_("Stripe charge"), max_length=64, blank=True)
    balance_transaction_id = models.CharField(
        _("Stripe balance transaction"), max_length=64, blank=True, db_index=True
    )
    #: The receipt (P-02-T10): its number, the PDF in the organisation's Documents, when emailed.
    receipt_number = models.CharField(_("receipt number"), max_length=32, blank=True)
    receipt_document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("receipt"),
    )
    receipt_sent_at = models.DateTimeField(_("receipt emailed at"), null=True, blank=True)
    succeeded_at = models.DateTimeField(_("succeeded at"), null=True, blank=True)
    stripe_event_created = models.DateTimeField(_("last event at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("online payment")
        verbose_name_plural = _("online payments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(payment_intent_id__startswith="pi_"),
                name="payments_online_intent_format",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=OnlinePaymentStatus.values),
                name="payments_online_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0)
                & models.Q(amount__lte=models.F("balance_snapshot")),
                name="payments_online_amount_within_balance",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="succeeded") | models.Q(succeeded_at__isnull=False),
                name="payments_online_succeeded_at",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("invoice", "status"), name="payments_online_invoice"),
        ]

    def __str__(self) -> str:
        return self.payment_intent_id


class PurchaseStatus(models.TextChoices):
    """``open`` — the Checkout session is waiting for the buyer; ``processing`` — paid by PAD,
    waiting for the debit to clear; ``fulfilled`` — paid, the records are made (practice invoice
    and payment, the organisation's bill, the engagement); ``failed`` — the payment failed (PAD
    debit refused); ``expired`` — the session closed unpaid (nothing was created)."""

    OPEN = "open", _("Waiting for payment")
    PROCESSING = "processing", _("Payment pending")
    FULFILLED = "fulfilled", _("Paid")
    FAILED = "failed", _("Payment failed")
    EXPIRED = "expired", _("Checkout expired")


class BillOutcome(models.TextChoices):
    """What happened on the organisation's side (P-03-T05)."""

    PENDING = "", _("Not yet")
    RECORDED = "recorded", _("Bill recorded, marked paid")
    DISABLED = "disabled", _("Skipped: turned off in the organisation's settings")
    NO_ACCOUNTING = "no_accounting", _("Skipped: the organisation doesn't have Accounting")


class ServicePurchase(PracticeOwnedModel):
    """One purchase of a practice service by an organisation it serves, in the portal (P-03-T02).

    A **practice record** (like an engagement, ``PracticeOwnedModel``): it belongs to the
    practice selling the service and *names* the buying ``organisation``; the portal reads the
    organisation's own purchases, the practice lists all of its own.

    The price is **snapshotted when checkout starts** (``description``, ``billing_type``,
    ``quantity``, ``unit_price``, ``subtotal``) together with the **tax** worked out by place of
    supply (G-02): ``tax_code`` (the sales code key in the practice's billing organisation),
    ``tax_lines`` (``[{"key", "name", "rate", "amount"}]``), ``tax_total`` and ``total`` (a database
    check: ``total = subtotal + tax_total``). A later price change never touches it.

    ``checkout_session_id`` (``cs_…``) is the Stripe Checkout session on the practice's connected
    account (``gateway``) — **unique**: one fulfilment per session even when Stripe re-sends the
    event (P-03-T04). ``idempotency_key`` (unique) keeps a double click from opening a second
    session. After payment: ``invoice`` / ``online_payment`` in the practice's billing organisation
    (``billing_organisation``, D-03a / D-05), ``bill`` in the buyer's books (E-02, or
    ``bill_outcome`` saying why not) and the ``engagement`` (O-02). The numbers are kept beside
    the links so the practice's list can show them without reading another organisation's rows.
    """

    organisation = models.ForeignKey(
        "tenancy.Organisation",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("organisation"),
    )
    service = models.ForeignKey(
        "practice.Service",
        on_delete=models.PROTECT,
        related_name="purchases",
        verbose_name=_("service"),
    )
    gateway = models.ForeignKey(
        PaymentGatewayAccount,
        on_delete=models.PROTECT,
        related_name="service_purchases",
        verbose_name=_("gateway account"),
    )
    billing_organisation = models.ForeignKey(
        "tenancy.Organisation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("practice's billing organisation"),
    )
    description = models.CharField(_("description"), max_length=200)
    billing_type = models.CharField(_("billing"), max_length=12)
    quantity = models.DecimalField(_("quantity"), max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(_("unit price"), max_digits=18, decimal_places=2)
    subtotal = models.DecimalField(_("price before tax"), max_digits=18, decimal_places=2)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    tax_code = models.CharField(_("tax code"), max_length=60)
    tax_lines = models.JSONField(_("tax lines"), default=list, blank=True)
    tax_total = models.DecimalField(_("tax"), max_digits=18, decimal_places=2, default=0)
    total = models.DecimalField(_("total"), max_digits=18, decimal_places=2)
    province = models.CharField(_("province of supply"), max_length=2, blank=True)
    checkout_session_id = models.CharField(
        _("Stripe Checkout session"), max_length=255, unique=True, null=True, blank=True
    )
    checkout_url = models.URLField(_("checkout page"), max_length=2000, blank=True)
    idempotency_key = models.CharField(_("idempotency key"), max_length=128, unique=True)
    payment_intent_id = models.CharField(_("Stripe payment intent"), max_length=64, blank=True)
    status = models.CharField(
        _("status"), max_length=12, choices=PurchaseStatus.choices, default=PurchaseStatus.OPEN
    )
    failure_message = models.CharField(_("why it failed"), max_length=255, blank=True)
    expires_at = models.DateTimeField(_("checkout expires at"), null=True, blank=True)
    fulfilled_at = models.DateTimeField(_("fulfilled at"), null=True, blank=True)
    invoice = models.ForeignKey(
        "sales.Invoice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("practice invoice"),
    )
    invoice_number = models.CharField(_("invoice number"), max_length=40, blank=True)
    online_payment = models.OneToOneField(
        OnlinePayment,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="service_purchase",
        verbose_name=_("online payment"),
    )
    bill = models.ForeignKey(
        "purchases.Bill",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("organisation's bill"),
    )
    bill_number = models.CharField(_("bill number"), max_length=40, blank=True)
    bill_outcome = models.CharField(
        _("bill"), max_length=16, choices=BillOutcome.choices, default="", blank=True
    )
    engagement = models.ForeignKey(
        "practice.Engagement",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("engagement"),
    )

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("service purchase")
        verbose_name_plural = _("service purchases")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(checkout_session_id__isnull=True)
                | models.Q(checkout_session_id__startswith="cs_"),
                name="payments_purchase_session_format",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PurchaseStatus.values),
                name="payments_purchase_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(bill_outcome__in=BillOutcome.values),
                name="payments_purchase_bill_outcome_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(total=models.F("subtotal") + models.F("tax_total"))
                & models.Q(subtotal__gte=0)
                & models.Q(tax_total__gte=0)
                & models.Q(quantity__gt=0),
                name="payments_purchase_total",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="fulfilled") | models.Q(fulfilled_at__isnull=False),
                name="payments_purchase_fulfilled_at",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "created_at"), name="payments_purchase_org"),
            models.Index(fields=("practice", "status"), name="payments_purchase_practice"),
        ]

    def __str__(self) -> str:
        return f"{self.description} — {self.organisation_id}"


# ---- refunds & disputes (P-05) --------------------------------------------------------------


class RefundReason(models.TextChoices):
    REQUESTED = "requested_by_customer", _("Requested by the customer")
    DUPLICATE = "duplicate", _("Duplicate payment")
    FRAUDULENT = "fraudulent", _("Fraudulent payment")
    OTHER = "other", _("Other")


class RefundStatus(models.TextChoices):
    """Stripe's refund status: ``pending`` (sent, the money is on its way back), ``succeeded``,
    ``failed`` / ``canceled`` (the money stayed: the posting is reversed), ``requires_action``."""

    PENDING = "pending", _("Pending")
    REQUIRES_ACTION = "requires_action", _("Needs action")
    SUCCEEDED = "succeeded", _("Succeeded")
    FAILED = "failed", _("Failed")
    CANCELED = "canceled", _("Cancelled")


class RefundSource(models.TextChoices):
    NUMO9 = "numo9", _("Numo9")
    DASHBOARD = "dashboard", _("Stripe dashboard")


class OnlineRefund(OrgOwnedModel):
    """A refund of an online payment (P-05-T02), made in Numo9 or found in Stripe.

    ``payment`` is the ``OnlinePayment`` refunded (an invoice payment, P-02, or a service
    purchase in the practice's billing organisation, P-03); ``amount`` ≤ what the payment captured
    less what was already refunded (``refunds.refundable``). ``stripe_refund_id`` (``re_…``) is
    unique: a refund made in Numo9 and seen again in ``charge.refunded`` / ``refund.updated`` — or
    one made in the Stripe dashboard — exists once (P-05-T04); ``idempotency_key`` (unique) keeps a
    double click from refunding twice. ``journal_entry`` is the posting (Dr Accounts receivable /
    Cr Stripe Clearing through the D-06 credit-refund path, P-05-T03), ``reversal_entry`` its
    reversal when Stripe reports the refund failed; ``posted_on`` the date it was posted on (the
    first open day when the payment's period is locked) and ``reference`` the note naming the
    original payment.
    """

    payment = models.ForeignKey(
        OnlinePayment,
        on_delete=models.PROTECT,
        related_name="refunds",
        verbose_name=_("online payment"),
    )
    amount = models.DecimalField(_("amount"), max_digits=18, decimal_places=2)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    reason = models.CharField(
        _("reason"), max_length=24, choices=RefundReason.choices, default=RefundReason.REQUESTED
    )
    note = models.CharField(_("note"), max_length=255, blank=True)
    stripe_refund_id = models.CharField(
        _("Stripe refund"), max_length=64, unique=True, null=True, blank=True
    )
    idempotency_key = models.CharField(_("idempotency key"), max_length=128, unique=True)
    status = models.CharField(
        _("status"), max_length=16, choices=RefundStatus.choices, default=RefundStatus.PENDING
    )
    source = models.CharField(
        _("made in"), max_length=10, choices=RefundSource.choices, default=RefundSource.NUMO9
    )
    failure_message = models.CharField(_("why it failed"), max_length=255, blank=True)
    journal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    reversal_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal journal"),
    )
    posted_on = models.DateField(_("posted on"), null=True, blank=True)
    reference = models.CharField(_("reference"), max_length=255, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("online refund")
        verbose_name_plural = _("online refunds")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(stripe_refund_id__isnull=True)
                | models.Q(stripe_refund_id__startswith="re_")
                | models.Q(stripe_refund_id__startswith="pyr_"),
                name="payments_refund_id_format",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payments_refund_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=RefundStatus.values),
                name="payments_refund_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(reason__in=RefundReason.values),
                name="payments_refund_reason_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.stripe_refund_id or f"refund {self.public_id}"


class DisputeStatus(models.TextChoices):
    """Stripe's dispute status."""

    WARNING_NEEDS_RESPONSE = "warning_needs_response", _("Inquiry — needs response")
    WARNING_UNDER_REVIEW = "warning_under_review", _("Inquiry — under review")
    WARNING_CLOSED = "warning_closed", _("Inquiry closed")
    NEEDS_RESPONSE = "needs_response", _("Needs response")
    UNDER_REVIEW = "under_review", _("Under review")
    WON = "won", _("Won")
    LOST = "lost", _("Lost")


#: Statuses waiting for the organisation's evidence.
NEEDS_RESPONSE = (DisputeStatus.WARNING_NEEDS_RESPONSE, DisputeStatus.NEEDS_RESPONSE)


class DisputeOutcome(models.TextChoices):
    OPEN = "", _("Open")
    WON = "won", _("Won")
    LOST = "lost", _("Lost")


class PaymentDispute(OrgOwnedModel):
    """A card dispute (chargeback) on an online payment (P-05-T02), from Stripe's events.

    ``stripe_dispute_id`` (``dp_…`` / ``du_…``) is unique: each Stripe dispute exists once,
    whatever events arrive. ``status`` follows Stripe; ``evidence_due_by`` is the response
    deadline ("Needs response by", P-05-T08); ``outcome`` is set when it closes, with the dispute
    ``fee`` Stripe charged. Postings (P-05-T05): ``loss_entry`` — a lost dispute reverses the
    payment (Dr AR / Cr Stripe Clearing) and books the fee (Dr processing fees / Cr Stripe
    Clearing); ``reinstate_entry`` — a dispute won after a loss was posted puts the payment back.
    ``evidence`` is the pack built for Stripe (P-05-T06: items, file ids), ``evidence_submitted_at``
    when it was sent; ``notified_at`` when the people who answer were told (P-05-T09).
    """

    payment = models.ForeignKey(
        OnlinePayment,
        on_delete=models.PROTECT,
        related_name="disputes",
        verbose_name=_("online payment"),
    )
    stripe_dispute_id = models.CharField(_("Stripe dispute"), max_length=64, unique=True)
    charge_id = models.CharField(_("Stripe charge"), max_length=64, blank=True)
    reason = models.CharField(_("reason"), max_length=40, blank=True)
    amount = models.DecimalField(_("amount"), max_digits=18, decimal_places=2)
    currency = models.CharField(_("currency"), max_length=3, default="CAD")
    status = models.CharField(
        _("status"),
        max_length=24,
        choices=DisputeStatus.choices,
        default=DisputeStatus.NEEDS_RESPONSE,
    )
    evidence_due_by = models.DateTimeField(_("needs response by"), null=True, blank=True)
    outcome = models.CharField(
        _("outcome"), max_length=4, choices=DisputeOutcome.choices, default="", blank=True
    )
    fee = models.DecimalField(_("dispute fee"), max_digits=18, decimal_places=2, default=0)
    loss_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("loss journal"),
    )
    reinstate_entry = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reinstatement journal"),
    )
    evidence = models.JSONField(_("evidence"), default=dict, blank=True)
    evidence_submitted_at = models.DateTimeField(_("evidence submitted at"), null=True, blank=True)
    notified_at = models.DateTimeField(_("people told at"), null=True, blank=True)
    closed_at = models.DateTimeField(_("closed at"), null=True, blank=True)
    stripe_event_created = models.DateTimeField(_("last event at"), null=True, blank=True)

    class Meta:
        ordering = ("evidence_due_by", "-created_at", "-id")
        verbose_name = _("payment dispute")
        verbose_name_plural = _("payment disputes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(stripe_dispute_id__startswith="dp_")
                | models.Q(stripe_dispute_id__startswith="du_"),
                name="payments_dispute_id_format",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=DisputeStatus.values),
                name="payments_dispute_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(outcome__in=DisputeOutcome.values),
                name="payments_dispute_outcome_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0) & models.Q(fee__gte=0),
                name="payments_dispute_amounts",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("status", "evidence_due_by"), name="payments_dispute_due"),
        ]

    def __str__(self) -> str:
        return self.stripe_dispute_id

    @property
    def needs_response(self) -> bool:
        return self.status in NEEDS_RESPONSE


class PaymentPreference(OrgOwnedModel):
    """How an organisation's invoices are paid online, set by level (D-08-T06, P-04-T06).

    One row per level: the **organisation default** (no target), a **contact** override, one
    **recurring invoice** (P-04: the invoices it generates) or one **invoice**'s choice.
    ``include_pay_link`` — put the chain pay link (Pay now block, PDF payment box with QR) on the
    invoice's emails and PDF; ``auto_collect`` — charge the payment method on file (P-04). ``None``
    means "as the level above" (invoice → recurring invoice → contact → organisation). Read by
    ``numo9.payments.preferences``.
    """

    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("contact"),
    )
    invoice = models.ForeignKey(
        "sales.Invoice",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("invoice"),
    )
    recurring_template = models.ForeignKey(
        "sales.RecurringInvoiceTemplate",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("recurring invoice"),
    )
    include_pay_link = models.BooleanField(_("include the pay link"), null=True, blank=True)
    #: P-04: charge the payment method on file when the invoice is approved (``None`` = as the level
    #: above; the organisation's default is off). Turned off on the contact when its mandate is
    #: revoked (P-04-T05).
    auto_collect = models.BooleanField(_("collect automatically"), null=True, blank=True)
    #: P-04-T08, organisation default row only: retries after a failed automatic collection
    #: (default 2) and the days between them (default 3).
    collect_retries = models.PositiveSmallIntegerField(
        _("retries after a failed collection"), null=True, blank=True
    )
    collect_retry_days = models.PositiveSmallIntegerField(
        _("days between retries"), null=True, blank=True
    )

    class Meta:
        verbose_name = _("payment preference")
        verbose_name_plural = _("payment preferences")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(
                    models.Q(contact__isnull=True, recurring_template__isnull=True)
                    | models.Q(invoice__isnull=True, recurring_template__isnull=True)
                    | models.Q(contact__isnull=True, invoice__isnull=True)
                ),
                name="payments_preference_one_level",
            ),
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(
                    contact__isnull=True, invoice__isnull=True, recurring_template__isnull=True
                ),
                name="payments_preference_one_default",
            ),
            models.UniqueConstraint(
                fields=("recurring_template",),
                condition=models.Q(recurring_template__isnull=False),
                name="payments_preference_one_per_template",
            ),
            models.UniqueConstraint(
                fields=("contact",),
                condition=models.Q(contact__isnull=False),
                name="payments_preference_one_per_contact",
            ),
            models.UniqueConstraint(
                fields=("invoice",),
                condition=models.Q(invoice__isnull=False),
                name="payments_preference_one_per_invoice",
            ),
        ]

    def __str__(self) -> str:
        level = "invoice" if self.invoice_id else "contact" if self.contact_id else "organisation"
        return f"payment preference ({level})"


class MandateMethod(models.TextChoices):
    ACSS_DEBIT = "acss_debit", _("Pre-authorized debit (PAD)")
    CARD = "card", _("Card")


class MandateStatus(models.TextChoices):
    """``setup_pending`` — a setup link was sent, the payer hasn't authorized yet;
    ``verification_pending`` — PAD authorized, micro-deposits not confirmed yet; ``active`` — can be
    charged; ``failed`` — the setup failed; ``revoked`` — the payer (or the bank) cancelled the
    mandate; ``removed`` — the organisation removed it (detached at Stripe)."""

    SETUP_PENDING = "setup_pending", _("Setup link sent")
    VERIFICATION_PENDING = "verification_pending", _("Verification pending")
    ACTIVE = "active", _("Active")
    FAILED = "failed", _("Setup failed")
    REVOKED = "revoked", _("Revoked")
    REMOVED = "removed", _("Removed")


class PaymentMandate(OrgOwnedModel):
    """A payment method a customer authorized for automatic collection (P-04-T02): a Canadian
    pre-authorized debit mandate (ACSS Debit) or a card saved for off-session charges, on the
    organisation's connected account.

    **Stored at Stripe only**: Numo9 keeps Stripe's ids (customer, setup intent, payment method,
    mandate), the status and what the screens show — ``display_last4`` (4 digits at most) and
    ``bank_name`` (the bank, or the card brand). There is deliberately **no column** for an
    account, transit, institution or card number, an expiry or a security code (PCI and PAD data
    stay with Stripe; P-04-T11 checks it).

    One row per authorization: created ``setup_pending`` when a setup link is sent (the link's
    token is stored hashed: ``setup_token_hash``, ``setup_expires_at``), ``active`` once Stripe
    confirms (``authorized_at``), ``revoked`` / ``removed`` with ``revoked_at``. At most one
    ``active`` mandate per contact and method (a new authorization replaces the old one).
    """

    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("contact"),
    )
    gateway = models.ForeignKey(
        PaymentGatewayAccount,
        on_delete=models.PROTECT,
        related_name="mandates",
        verbose_name=_("gateway account"),
    )
    method = models.CharField(
        _("method"), max_length=12, choices=MandateMethod.choices, default=MandateMethod.ACSS_DEBIT
    )
    status = models.CharField(
        _("status"),
        max_length=24,
        choices=MandateStatus.choices,
        default=MandateStatus.SETUP_PENDING,
    )
    stripe_customer_id = models.CharField(_("Stripe customer"), max_length=64, blank=True)
    setup_intent_id = models.CharField(_("Stripe setup intent"), max_length=64, blank=True)
    payment_method_id = models.CharField(_("Stripe payment method"), max_length=64, blank=True)
    mandate_id = models.CharField(_("Stripe mandate"), max_length=64, blank=True)
    display_last4 = models.CharField(_("last 4 digits"), max_length=4, blank=True)
    bank_name = models.CharField(_("bank or card brand"), max_length=80, blank=True)
    setup_token_hash = models.CharField(_("setup link hash"), max_length=64, blank=True)
    setup_token_hint = models.CharField(_("setup link ends with"), max_length=8, blank=True)
    setup_expires_at = models.DateTimeField(_("setup link expires at"), null=True, blank=True)
    authorized_at = models.DateTimeField(_("authorized at"), null=True, blank=True)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    revoked_reason = models.CharField(_("why it ended"), max_length=40, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("payment mandate")
        verbose_name_plural = _("payment mandates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(method__in=MandateMethod.values),
                name="payments_mandate_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=MandateStatus.values),
                name="payments_mandate_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(display_last4__regex=r"^[0-9]{0,4}$"),
                name="payments_mandate_last4_digits",
            ),
            models.CheckConstraint(
                condition=models.Q(stripe_customer_id="")
                | models.Q(stripe_customer_id__startswith="cus_"),
                name="payments_mandate_customer_format",
            ),
            models.CheckConstraint(
                condition=models.Q(setup_intent_id="")
                | models.Q(setup_intent_id__startswith="seti_"),
                name="payments_mandate_setup_intent_format",
            ),
            models.CheckConstraint(
                condition=models.Q(payment_method_id="")
                | models.Q(payment_method_id__startswith="pm_"),
                name="payments_mandate_payment_method_format",
            ),
            models.CheckConstraint(
                condition=models.Q(setup_token_hash="")
                | models.Q(setup_token_hash__regex=r"^[0-9a-f]{64}$"),  # noqa: S106
                name="payments_mandate_token_hash_format",
            ),
            models.UniqueConstraint(
                fields=("setup_intent_id",),
                condition=~models.Q(setup_intent_id=""),
                name="payments_mandate_setup_intent_unique",
            ),
            models.UniqueConstraint(
                fields=("setup_token_hash",),
                condition=~models.Q(setup_token_hash=""),
                name="payments_mandate_token_unique",
            ),
            models.UniqueConstraint(
                fields=("contact", "method"),
                condition=models.Q(status="active", deleted_at__isnull=True),
                name="payments_mandate_one_active",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("contact", "status"), name="payments_mandate_contact"),
            models.Index(fields=("payment_method_id",), name="payments_mandate_pm"),
        ]

    def __str__(self) -> str:
        shown = f"{self.bank_name} •••• {self.display_last4}".strip() if self.display_last4 else ""
        return shown or f"mandate {self.public_id}"

    @property
    def is_active(self) -> bool:
        return self.status == MandateStatus.ACTIVE

    @property
    def is_live_link(self) -> bool:
        """A setup link that still works (setup pending, not expired)."""
        expires = self.setup_expires_at
        return self.status == MandateStatus.SETUP_PENDING and (
            expires is None or expires > timezone.now()
        )


class ConnectCustomer(OrgOwnedModel):
    """The Stripe Customer of a contact on the organisation's connected account (P-04-T03) — the
    owner of its saved payment methods and mandates. One per (gateway, contact); created with an
    idempotency key derived from both, so a retried or concurrent request can't make a second one at
    Stripe either (``numo9.payments.customers.ensure_customer``)."""

    contact = models.ForeignKey(
        "contacts.Contact", on_delete=models.PROTECT, related_name="+", verbose_name=_("contact")
    )
    gateway = models.ForeignKey(
        PaymentGatewayAccount,
        on_delete=models.PROTECT,
        related_name="customers",
        verbose_name=_("gateway account"),
    )
    customer_id = models.CharField(_("Stripe customer"), max_length=64, unique=True)

    class Meta:
        verbose_name = _("Stripe customer")
        verbose_name_plural = _("Stripe customers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(customer_id__startswith="cus_"),
                name="payments_customer_id_format",
            ),
            models.UniqueConstraint(
                fields=("gateway", "contact"),
                condition=models.Q(deleted_at__isnull=True),
                name="payments_customer_one_per_contact",
            ),
        ]

    def __str__(self) -> str:
        return self.customer_id


class CollectionStatus(models.TextChoices):
    SCHEDULED = "scheduled", _("Scheduled")
    PROCESSING = "processing", _("Debit pending")
    SUCCEEDED = "succeeded", _("Collected")
    STOPPED = "stopped", _("Stopped")


class AutoCollection(OrgOwnedModel):
    """The automatic collection of one invoice (P-04-T07, T08): which mandate, how many attempts,
    when the next one is due. One row per invoice. ``scheduled`` → the charge job tries on
    ``next_attempt_on`` (at most once per invoice revision per day — the OnlinePayment idempotency
    key ``mandate:<mandate>:<revision>:<date>``); ``processing`` while a debit is pending;
    ``succeeded``; or ``stopped`` (paid another way, no method on file, retries used up —
    ``stop_reason``)."""

    invoice = models.OneToOneField(
        "sales.Invoice",
        on_delete=models.PROTECT,
        related_name="auto_collection",
        verbose_name=_("invoice"),
    )
    mandate = models.ForeignKey(
        PaymentMandate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="collections",
        verbose_name=_("payment mandate"),
    )
    status = models.CharField(
        _("status"),
        max_length=12,
        choices=CollectionStatus.choices,
        default=CollectionStatus.SCHEDULED,
    )
    attempts = models.PositiveSmallIntegerField(_("attempts"), default=0)
    next_attempt_on = models.DateField(_("next attempt on"), null=True, blank=True)
    last_attempt_on = models.DateField(_("last attempt on"), null=True, blank=True)
    last_error = models.CharField(_("last failure"), max_length=255, blank=True)
    stop_reason = models.CharField(_("why it stopped"), max_length=40, blank=True)

    class Meta:
        verbose_name = _("automatic collection")
        verbose_name_plural = _("automatic collections")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=CollectionStatus.values),
                name="payments_collection_status_valid",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("next_attempt_on",),
                condition=models.Q(status="scheduled"),
                name="payments_collection_due",
            ),
        ]

    def __str__(self) -> str:
        return f"auto-collection of {self.invoice_id}"
