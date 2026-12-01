from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CurrenciesConfig(AppConfig):
    """Multi-currency (R-01): the ISO 4217 list, the currencies an organisation enabled, daily
    published rates (Bank of Canada) and the organisation's own rates."""

    name = "numo9.currencies"
    label = "currencies"
    verbose_name = _("Currencies")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["currencies.OrgCurrency"] = _sweep_org_currency
        SWEEP_FACTORIES["currencies.ExchangeRate"] = _sweep_exchange_rate
        SWEEP_FACTORIES["currencies.FxRevaluation"] = _sweep_revaluation


def _sweep_org_currency(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import Currency, OrgCurrency

    with org_context(organisation):
        # Every organisation's codes (unscoped manager), so two organisations never share one.
        used = set(OrgCurrency._base_manager.values_list("currency", flat=True))
        free = [
            c
            for c in Currency.objects.exclude(code="CAD").values_list("code", flat=True)
            if c not in used
        ]
        # A natural key (the code is in the URL): each organisation gets a code no other
        # organisation has, so the sweep's "Org 1's id in Org 2's URL" check finds nothing in Org 2.
        if not free:
            from .seed import seed_currencies

            seed_currencies(Currency)
            free = [
                c
                for c in Currency.objects.exclude(code="CAD").values_list("code", flat=True)
                if c not in used
            ]
        code = free[0]
        row = OrgCurrency(organisation=organisation, currency=code)
        row.save()
        return row


def _sweep_exchange_rate(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import ExchangeRate

    with org_context(organisation):
        day = dt.date(2000, 1, 1) + dt.timedelta(days=ExchangeRate.objects.count())
        row = ExchangeRate(
            organisation=organisation,
            date=day,
            from_currency="USD",
            to_currency="CAD",
            rate="1.3500000000",
            reason="Sweep",
        )
        row.save()
        return row


def _sweep_revaluation(organisation: Any) -> Any:
    """A posted revaluation (R-02-T07) with its journal, for the tenant sweep."""
    import datetime as dt
    from decimal import Decimal

    from numo9.ledger.models import Account
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.tenancy.context import org_context

    from .models import FxRevaluation

    with org_context(organisation):
        day = dt.date(2001, 1, 31) + dt.timedelta(days=FxRevaluation.objects.count())
        accounts = []
        for code, kind, subtype in (
            ("1199", "asset", "current_asset"),
            ("4599", "revenue", "other_income"),
        ):
            account = Account.objects.filter(code=code).first()
            if account is None:
                account = Account(
                    organisation=organisation,
                    code=code,
                    name_i18n={"en-ca": f"Sweep {code}"},
                    type=kind,
                    subtype=subtype,
                )
                account.save()
            accounts.append(account)
        entry = post_journal(
            JournalSpec(
                date=day,
                type="adjustment",
                lines=(
                    LineSpec(accounts[0], debit=Decimal("1.00")),
                    LineSpec(accounts[1], credit=Decimal("1.00")),
                ),
            ),
            organisation=organisation,
            user=None,
        )
        row = FxRevaluation(
            organisation=organisation,
            date=day,
            reverse_on=day + dt.timedelta(days=1),
            total=Decimal(1),
            journal_entry=entry,
        )
        row.save()
        return row
