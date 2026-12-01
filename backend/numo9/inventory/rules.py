"""The exceptions-engine rule of inventory (H-04-T17, K-09 registry): **INVENTORY_GL_MISMATCH**
— an inventory account's GL balance differs from the valuation of the stock that posts to it
(``numo9.inventory.tieout``): the books were changed around the stock (a manual journal to an
inventory account, a stock journal reversed by hand…). One finding per account, critical. The
plan names it ``inventory_gl_mismatch``; the registry's codes are upper case. Registered from
``InventoryConfig.ready``."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.utils.translation import gettext_lazy

from numo9.assurance.models import Severity
from numo9.assurance.rules.base import Context, Hit, Rule, register


@register
class InventoryGlMismatch(Rule):
    code = "INVENTORY_GL_MISMATCH"
    name = gettext_lazy("Inventory GL differs from the stock valuation")
    description = gettext_lazy(
        "An inventory account's balance in the general ledger isn't the value of the stock that "
        "posts to it."
    )
    explanation = gettext_lazy(
        "%(account)s has %(gl)s in the general ledger but the stock posting to it is valued at "
        "%(valuation)s (difference %(difference)s). Look for a manual journal to the inventory "
        "account or a stock journal reversed by hand, and correct it with a stock adjustment or "
        "a journal."
    )
    default_severity = Severity.CRITICAL
    money_keys = ("gl", "valuation", "difference")

    def evaluate(self, ctx: Context) -> Iterable[Hit]:
        from numo9.inventory.tieout import differences

        for row in differences(ctx.organisation, ctx.today):
            account: Any = row.account
            yield Hit(
                "ledger.Account" if account is not None else "tenancy.Organisation",
                str(account.public_id if account is not None else ctx.organisation.public_id),
                str(account) if account is not None else ctx.organisation.name,
                abs(row.difference),
                {
                    "account": str(account) if account is not None else "—",
                    "gl": f"{row.gl:.2f}",
                    "valuation": f"{row.valuation:.2f}",
                    "difference": f"{row.difference:.2f}",
                },
            )
