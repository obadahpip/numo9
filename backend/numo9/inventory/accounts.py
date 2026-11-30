"""Accounts stock postings use (H-04).

- ``inventory_account(item)`` — the item's inventory account, else the organisation's
  (``numo9.items.provisioning``: the ``inventory`` system account or the first Inventory-type
  asset; created when the chart has none, H-01-T08);
- ``cogs_account(item)`` — the item's cost-of-goods-sold account, else the organisation's
  (provisioned the same way);
- ``grni_account(organisation)`` — **Goods received not invoiced** (GRNI): the current liability
  a goods receipt credits until the supplier's bill clears it (H-04-T06). Found by its English
  name; created on first use as *2150 Goods received not invoiced* (GIFI 2620, the next free
  code from 2150 to 2159 when taken), like the holdbacks account of E-02.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from .models import InventoryError

GRNI_NAME = "Goods received not invoiced"
GRNI_NAME_FR = "Marchandises reçues non facturées"
GRNI_CODES = [str(code) for code in range(2150, 2160)]
GRNI_GIFI = "2620"


def inventory_account(item: Any) -> Any:
    if item.inventory_account_id is not None:
        return item.inventory_account
    from numo9.items.provisioning import apply, find_inventory

    found = find_inventory(item.organisation)
    return found if found is not None else apply(item.organisation)["inventory"]


def cogs_account(item: Any) -> Any:
    if item.cogs_account_id is not None:
        return item.cogs_account
    from numo9.items.provisioning import apply, find_cogs

    found = find_cogs(item.organisation)
    return found if found is not None else apply(item.organisation)["cogs"]


def grni_account(organisation: Any) -> Any:
    from numo9.ledger.models import Account, AccountStatus, AccountSubtype, AccountType

    live = Account._base_manager.filter(
        organisation_id=organisation.pk, deleted_at__isnull=True, status=AccountStatus.ACTIVE
    )
    for account in live.filter(subtype=AccountSubtype.CURRENT_LIABILITY):
        if account.name_in("en-ca").strip().lower() == GRNI_NAME.lower():
            return account
    taken = set(
        Account._base_manager.filter(
            organisation_id=organisation.pk, code__in=GRNI_CODES
        ).values_list("code", flat=True)
    )
    code = next((c for c in GRNI_CODES if c not in taken), None)
    if code is None:
        raise InventoryError(
            _(
                "Add a Goods received not invoiced account (current liability) to the chart of "
                "accounts to receive tracked stock."
            ),
            code="inventory.account.grni",
        )
    account = Account(
        organisation=organisation,
        code=code,
        name_i18n={"en-ca": GRNI_NAME, "fr-ca": GRNI_NAME_FR},
        type=AccountType.LIABILITY,
        subtype=AccountSubtype.CURRENT_LIABILITY,
        gifi_id=GRNI_GIFI,
    )
    account.save()
    return account
