"""Currencies and exchange rates (R-01).

``Currency`` (R-01-T01) — the ISO 4217 list as **platform data** (the same for every
organisation): ``code`` (``CAD``, ``USD``…), the English and French names and ``minor_units``
(decimals: 2 for CAD, 0 for JPY, 3 for KWD). Seeded from ``data/iso4217.json`` — the active codes
of ``numo9.contacts.validators.ISO_4217``; a later ISO amendment adds a data migration (a retired
code is made inactive, never deleted: documents keep it).

``OrgCurrency`` — a foreign currency an organisation has **enabled** (gap-11: multi-currency is
part of the Accounting product). The base currency (``OrganisationSettings.base_currency``, CAD)
is always available and is never a row here. One row per organisation and currency; disabling
keeps the row (``is_enabled`` false) so its rate history stays readable.

``FeedRate`` — a published daily rate as **platform data**: ``rate`` is the value of one unit of
``currency`` in CAD on ``date`` from ``provider`` (``boc`` — the Bank of Canada Valet API,
R-01-T02), 10 decimals. One row per provider, date and currency; the nightly job (R-01-T03)
writes them for every currency the provider publishes, once for all organisations.

``ExchangeRate`` — an organisation's **own** rate for a day: ``from_currency`` → ``to_currency``
(one unit of *from* is ``rate`` units of *to*; foreign → CAD as stored by the feed), with its
``source`` — ``manual`` (an override typed by a user, with the required ``reason``, R-01-T05) or
``import`` (rates loaded from a file, e.g. a conversion, Phase 5). Feed rates are not copied into
every organisation: the resolver (R-01-T04) reads the organisation's rate first and then the
feed. Unique per organisation, date, pair and source (live rows); the rate is above zero and the
two currencies differ (database checks).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.contacts.validators import validate_currency
from numo9.tenancy.models import OrgOwnedModel

#: Decimals of a stored rate (rates are stored with 6–10 significant decimals, R-01 rule).
RATE_DECIMALS = 10
RATE_DIGITS = 20
#: The provider key of the Bank of Canada Valet feed (R-01-T02).
BANK_OF_CANADA = "boc"


class Currency(models.Model):
    """One ISO 4217 currency (platform data; module docstring)."""

    code = models.CharField(_("code"), max_length=3, unique=True)
    name = models.CharField(_("name"), max_length=80)
    name_fr = models.CharField(_("French name"), max_length=80, blank=True)
    minor_units = models.PositiveSmallIntegerField(_("decimals"), default=2)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("code",)
        verbose_name = _("currency")
        verbose_name_plural = _("currencies")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(code__regex=r"^[A-Z]{3}$"), name="currencies_currency_code_iso"
            ),
            models.CheckConstraint(
                condition=models.Q(minor_units__lte=4), name="currencies_currency_minor_units_max"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.display_name}"

    @property
    def display_name(self) -> str:
        """The name in the active language (French names are shown from Phase 6)."""
        if (translation.get_language() or "").lower().startswith("fr") and self.name_fr:
            return self.name_fr
        return self.name


class OrgCurrency(AuditedModel, OrgOwnedModel):
    """A foreign currency enabled for the organisation (module docstring)."""

    currency = models.CharField(_("currency"), max_length=3, validators=[validate_currency])
    is_enabled = models.BooleanField(_("enabled"), default=True)

    class Meta:
        ordering = ("currency",)
        verbose_name = _("organisation currency")
        verbose_name_plural = _("organisation currencies")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "currency"),
                condition=models.Q(deleted_at__isnull=True),
                name="currencies_orgcurrency_one_per_org",
            ),
        ]

    def __str__(self) -> str:
        return str(self.currency)

    def clean(self) -> None:
        from numo9.orgsettings.service import get_settings

        if self.currency == get_settings(self.organisation).base_currency:
            raise ValidationError(
                {
                    "currency": ValidationError(
                        _("%(code)s is the organisation's base currency: it is always available."),
                        code="currencies.currency.is_base",
                        params={"code": self.currency},
                    )
                }
            )


class FeedRate(models.Model):
    """A published daily rate: one unit of ``currency`` in CAD (platform data; module docstring)."""

    provider = models.CharField(_("provider"), max_length=16, default=BANK_OF_CANADA)
    date = models.DateField(_("date"))
    currency = models.CharField(_("currency"), max_length=3, validators=[validate_currency])
    rate = models.DecimalField(_("rate"), max_digits=RATE_DIGITS, decimal_places=RATE_DECIMALS)
    fetched_at = models.DateTimeField(_("fetched at"), auto_now=True)

    class Meta:
        ordering = ("-date", "currency")
        verbose_name = _("published exchange rate")
        verbose_name_plural = _("published exchange rates")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("currency", "date"), name="currencies_feed_currency_date"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("provider", "date", "currency"), name="currencies_feedrate_one_per_day"
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gt=0), name="currencies_feedrate_rate_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date} 1 {self.currency} = {self.rate} CAD ({self.provider})"


class RateSource(models.TextChoices):
    MANUAL = "manual", _("Manual")
    IMPORT = "import", _("Imported")


class ExchangeRate(AuditedModel, OrgOwnedModel):
    """An organisation's own rate for a day (override or import; module docstring)."""

    date = models.DateField(_("date"))
    from_currency = models.CharField(
        _("from currency"), max_length=3, validators=[validate_currency]
    )
    to_currency = models.CharField(_("to currency"), max_length=3, validators=[validate_currency])
    rate = models.DecimalField(_("rate"), max_digits=RATE_DIGITS, decimal_places=RATE_DECIMALS)
    source = models.CharField(
        _("source"), max_length=8, choices=RateSource.choices, default=RateSource.MANUAL
    )
    reason = models.CharField(_("reason"), max_length=500, blank=True)

    class Meta:
        ordering = ("-date", "from_currency")
        verbose_name = _("exchange rate")
        verbose_name_plural = _("exchange rates")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "from_currency", "to_currency", "date"),
                name="currencies_rate_pair_date",
            ),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "date", "from_currency", "to_currency", "source"),
                condition=models.Q(deleted_at__isnull=True),
                name="currencies_exchangerate_one_per_day",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gt=0), name="currencies_exchangerate_rate_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(from_currency=models.F("to_currency")),
                name="currencies_exchangerate_two_currencies",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=RateSource.values),
                name="currencies_exchangerate_source_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(source=RateSource.MANUAL) | ~models.Q(reason=""),
                name="currencies_exchangerate_manual_has_reason",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.date} 1 {self.from_currency} = {self.rate} {self.to_currency}"

    def clean(self) -> None:
        errors: dict[str, Any] = {}
        if self.rate is not None and self.rate <= Decimal(0):
            errors["rate"] = ValidationError(
                _("Enter a rate above zero, e.g. 1.3684."), code="currencies.rate.not_positive"
            )
        if self.from_currency and self.from_currency == self.to_currency:
            errors["to_currency"] = ValidationError(
                _("A rate converts between two different currencies."),
                code="currencies.rate.same_currency",
            )
        if errors:
            raise ValidationError(errors)


class FxRevaluation(OrgOwnedModel):
    """An unrealised exchange revaluation (R-02-T07): the open foreign-currency receivables,
    payables and bank balances restated at the rate of ``date`` (a period end), posted as one
    adjusting journal that reverses itself on ``reverse_on`` — day 1 of the next period (C-03
    automatic reversal) — so the gain or loss is never realised twice.

    ``rows`` keeps what the preview showed and the journal posted: per account, contact and
    currency the foreign balance, the CAD it carried, the rate, the CAD revalued and the
    adjustment; ``total`` is the net unrealised gain (+) or loss (−)."""

    date = models.DateField(_("revaluation date"))
    reverse_on = models.DateField(_("reversed on"))
    rows = models.JSONField(_("rows"), default=list)
    total = models.DecimalField(
        _("unrealised gain or loss"), max_digits=18, decimal_places=2, default=Decimal("0.00")
    )
    journal_entry = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        related_name="fx_revaluation",
        verbose_name=_("journal"),
    )

    class Meta:
        ordering = ("-date", "-pk")
        verbose_name = _("exchange revaluation")
        verbose_name_plural = _("exchange revaluations")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "date"), name="currencies_reval_date"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(reverse_on__gt=models.F("date")),
                name="currencies_fxrevaluation_reverses_after",
            ),
        ]

    def __str__(self) -> str:
        return f"FX revaluation {self.date:%Y-%m-%d}"
