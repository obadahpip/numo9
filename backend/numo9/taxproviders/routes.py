"""The tax-payment route settings (P-06-T15) — what Settings ▸ Tax payment route reads and saves.

- ``route_data(organisation)`` — the saved route (assisted only when nothing is saved), the
  provider key, the default bank account, the bank-file format and EFT service, and the choices:
  the routes (the assisted route is always available — ``assisted_always``), the provider
  adapters the organisation may choose (flags on; the sandbox ones marked), its bank accounts and
  EFT services, the file formats;
- ``save_route(organisation, values, user)`` — create or change the one configuration (audited,
  A-04; the model's ``clean`` refuses with ``taxproviders.route.*`` codes); ids are public ids;
- ``test_connection(organisation, route=None, provider_key=None)`` — "Test connection": the
  adapter's ``health()`` (logged as a ``health`` provider call) for the provider route; for the
  bank-file route whether a file can be built (CSV, or CPA 005 with an EFT service); for assisted
  only, nothing to test. Never moves money.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from . import calls
from .interface import Health, ProviderError
from .models import BankFileFormat, Route, TaxPaymentRouteConfig, TaxProviderError
from .registry import registry


def _config(organisation: Any) -> TaxPaymentRouteConfig | None:
    with org_context(organisation):
        found: TaxPaymentRouteConfig | None = (
            TaxPaymentRouteConfig.objects.filter(deleted_at__isnull=True)
            .select_related("source_account", "bank_file_originator")
            .first()
        )
        return found


def _bank_row(bank: Any) -> dict[str, Any] | None:
    if bank is None:
        return None
    return {"id": str(bank.public_id), "name": bank.display_name}


def _originator_row(row: Any) -> dict[str, Any] | None:
    if row is None:
        return None
    return {"id": str(row.public_id), "name": row.name, "last4": row.originator_last4}


def route_data(organisation: Any) -> dict[str, Any]:
    from numo9.banking.models import BankAccount
    from numo9.eft.models import EFTOriginator

    config = _config(organisation)
    with org_context(organisation):
        banks = list(BankAccount.objects.filter(deleted_at__isnull=True).order_by("display_name"))
        originators = list(
            EFTOriginator.objects.filter(deleted_at__isnull=True, active=True).order_by("name")
        )
    return {
        "route": config.route if config else Route.ASSISTED_ONLY,
        "provider_key": config.provider_key if config else "",
        "source_account": _bank_row(config.source_account if config else None),
        "bank_file_format": config.bank_file_format if config else BankFileFormat.CPA005,
        "bank_file_originator": _originator_row(config.bank_file_originator if config else None),
        "saved": config is not None,
        "assisted_always": True,
        "routes": [{"value": value, "label": str(label)} for value, label in Route.choices],
        "providers": [
            {"key": entry.key, "label": entry.cls.label or entry.key, "sandbox": entry.sandbox}
            for entry in registry.available_for(organisation)
        ],
        "formats": [
            {"value": value, "label": str(label)} for value, label in BankFileFormat.choices
        ],
        "bank_accounts": [_bank_row(bank) for bank in banks],
        "originators": [_originator_row(row) for row in originators],
    }


def _by_public_id(model: Any, organisation: Any, value: Any, field: str, message: str) -> Any:
    if value in (None, ""):
        return None
    with org_context(organisation):
        found = (
            model.objects.filter(public_id=value, deleted_at__isnull=True).first()
            if _uuid(value)
            else None
        )
    if found is None:
        raise TaxProviderError.on(field, message, f"taxproviders.route.{field}")
    return found


def _uuid(value: Any) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def save_route(organisation: Any, values: dict[str, Any], user: Any = None) -> dict[str, Any]:
    from numo9.banking.models import BankAccount
    from numo9.eft.models import EFTOriginator

    config = _config(organisation) or TaxPaymentRouteConfig(organisation=organisation)
    with org_context(organisation):
        if "route" in values:
            config.route = str(values["route"] or "")
        if "provider_key" in values:
            config.provider_key = str(values["provider_key"] or "")
        if "bank_file_format" in values:
            config.bank_file_format = str(values["bank_file_format"] or "")
        if "source_account" in values:
            config.source_account = _by_public_id(
                BankAccount,
                organisation,
                values["source_account"],
                "source_account",
                _("Choose one of this organisation's bank accounts."),
            )
        if "bank_file_originator" in values:
            config.bank_file_originator = _by_public_id(
                EFTOriginator,
                organisation,
                values["bank_file_originator"],
                "bank_file_originator",
                _("Choose one of this organisation's EFT services."),
            )
        if (
            config.route == Route.PROVIDER
            and config.provider_key
            and not registry.usable(config.provider_key, organisation)
        ):
            raise TaxProviderError.on(
                "provider_key",
                _("%(key)s isn't available to this organisation.") % {"key": config.provider_key},
                "taxproviders.route.provider_unavailable",
            )
        if config.pk is None and getattr(user, "is_authenticated", False):
            config.created_by = user
        config.save()
    return route_data(organisation)


def _bank_file_health(config: TaxPaymentRouteConfig | None, fmt: str) -> Health:
    if fmt == BankFileFormat.CSV:
        return Health("bank_file", ok=True, configured=True, message=_("Ready: CSV files."))
    if config is None or config.bank_file_originator is None:
        return Health(
            "bank_file",
            ok=False,
            configured=False,
            message=_("Choose the EFT service the CPA 005 file is sent under."),
        )
    return Health(
        "bank_file",
        ok=True,
        configured=True,
        message=_("Ready: CPA 005 files under %(name)s.") % {"name": config.bank_file_originator},
    )


def test_connection(
    organisation: Any, route: str | None = None, provider_key: str | None = None
) -> dict[str, Any]:
    config = _config(organisation)
    chosen = route or (config.route if config else Route.ASSISTED_ONLY)
    if chosen == Route.ASSISTED_ONLY:
        health = Health(
            "assisted", ok=True, configured=True, message=_("Nothing to connect: you pay online.")
        )
    elif chosen == Route.BANK_FILE:
        fmt = config.bank_file_format if config else BankFileFormat.CPA005
        health = _bank_file_health(config, fmt)
    else:
        key = provider_key or (config.provider_key if config else "")
        if not key or not registry.usable(key, organisation):
            health = Health(
                key or "provider",
                ok=False,
                configured=False,
                message=_("Choose a payment provider this organisation may use."),
            )
        else:
            adapter = registry.get(key)
            try:
                health = calls.call(adapter, "health", adapter.health, organisation=organisation)
            except ProviderError as error:
                health = Health(key, ok=False, configured=True, message=str(error))
    return {
        "route": chosen,
        "provider_key": health.provider_key,
        "ok": health.ok,
        "configured": health.configured,
        "message": health.message,
        "latency_ms": health.latency_ms,
    }
