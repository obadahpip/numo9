"""Tax-payment provider data (P-06). Organisation data unless said otherwise.

``TaxPaymentRouteConfig`` (P-06-T04) — how an organisation pays its tax obligations from Numo9:

- ``route`` — ``provider`` (a payment service provider pays the CRA / Revenu Québec, P-06-T07 /
  T12), ``bank_file`` (Numo9 builds a bill-payment file the person uploads to online banking,
  P-06-T11) or ``assisted_only`` (pre-filled details + a deep link to CRA My Payment / Revenu
  Québec, then "record payment" — G-09). The assisted route is offered whatever the choice;
- ``provider_key`` — the adapter of the provider route (``numo9.taxproviders.registry``): kept
  empty for the other routes (``bank_file`` is the bank-file adapter's key by definition);
- ``source_account`` — the default bank account payments leave from (F-01 ``BankAccount`` of
  the organisation; each payment may choose another).

One live configuration per organisation; none means ``assisted_only``. Changes are audited
(A-04).
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel


class TaxProviderError(ValidationError):
    """A refused change: ``{field: [error]}`` with stable ``taxproviders.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> TaxProviderError:
        return cls({field: [ValidationError(message, code=code, params=params or None)]})


class Route(models.TextChoices):
    PROVIDER = "provider", _("Payment provider")
    BANK_FILE = "bank_file", _("Bank bill-payment file")
    ASSISTED_ONLY = "assisted_only", _("Assisted only (pay on the CRA or Revenu Québec site)")


BANK_FILE_KEY = "bank_file"


class TaxPaymentRouteConfig(AuditedModel, OrgOwnedModel):
    """The organisation's tax-payment route (module docstring)."""

    route = models.CharField(
        _("route"), max_length=16, choices=Route.choices, default=Route.ASSISTED_ONLY
    )
    provider_key = models.CharField(_("provider"), max_length=40, blank=True)
    source_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("default bank account"),
    )

    class Meta:
        verbose_name = _("tax-payment route")
        verbose_name_plural = _("tax-payment routes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="taxproviders_route_one_per_org",
            ),
            models.CheckConstraint(
                condition=models.Q(route__in=Route.values), name="taxproviders_route_valid"
            ),
            models.CheckConstraint(
                condition=~models.Q(route="provider") | ~models.Q(provider_key=""),
                name="taxproviders_route_provider_key",
            ),
        ]

    def __str__(self) -> str:
        return str(Route(self.route).label)

    def audit_label(self) -> str:
        return str(_("Tax-payment route"))

    @property
    def effective_provider_key(self) -> str:
        """The adapter key the route uses ("" for assisted only)."""
        if self.route == Route.PROVIDER:
            return self.provider_key
        if self.route == Route.BANK_FILE:
            return BANK_FILE_KEY
        return ""

    def clean(self) -> None:
        from .registry import registry

        if self.route not in Route.values:
            raise TaxProviderError.on(
                "route",
                _("Choose a payment provider, a bank file or assisted only."),
                "taxproviders.route.invalid",
            )
        if self.route == Route.PROVIDER:
            if not self.provider_key:
                raise TaxProviderError.on(
                    "provider_key",
                    _("Choose the payment provider."),
                    "taxproviders.route.provider_required",
                )
            if self.provider_key not in registry.provider_route_keys():
                raise TaxProviderError.on(
                    "provider_key",
                    _("%(key)s is not a payment provider Numo9 knows."),
                    "taxproviders.route.provider_unknown",
                    key=self.provider_key,
                )
        else:
            self.provider_key = ""
        if self.source_account_id is not None:
            from numo9.banking.models import BankAccount

            bank = BankAccount._base_manager.filter(pk=self.source_account_id).first()
            if (
                bank is None
                or bank.organisation_id != self.organisation_id
                or bank.deleted_at is not None
            ):
                raise TaxProviderError.on(
                    "source_account",
                    _("Choose one of this organisation's bank accounts."),
                    "taxproviders.route.source_account",
                )

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not kwargs.get("update_fields"):
            self.clean()
        super().save(*args, **kwargs)
