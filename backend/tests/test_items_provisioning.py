"""H-01-T08 — ``InventoryAccountProvisioner``: the first tracked item on a fresh organisation.

Acceptance: a fresh organisation's preview lists two accounts to create (1500 Inventory, GIFI 1121
and 5000 Cost of goods sold, GIFI 8320); confirming creates them (audited); the second tracked item
reuses them. With the template chart the existing Inventory and COGS accounts are used; a proposed
code already taken moves to the next free number.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.items import provisioning
from numo9.items.models import Item, ItemType
from numo9.ledger.models import Account
from numo9.ledger.template import load_template
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Fresh Goods Ltd.")


def shape(proposals: dict[str, Any]) -> dict[str, tuple[str, str, str, str]]:
    return {r: (p.action, p.code, p.name, p.gifi) for r, p in proposals.items()}


def test_fresh_org_preview_then_apply_then_reuse(org: Organisation) -> None:
    assert shape(provisioning.preview(org)) == {
        "inventory": ("create", "1500", "Inventory", "1121"),
        "cogs": ("create", "5000", "Cost of goods sold", "8320"),
    }
    assert provisioning.needs_confirmation(org)
    with org_context(org):
        assert Account.objects.count() == 0  # the preview changed nothing
    accounts = provisioning.apply(org)
    inventory, cogs = accounts["inventory"], accounts["cogs"]
    assert (inventory.code, inventory.subtype, inventory.system_role, inventory.gifi_id) == (
        "1500",
        "inventory",
        "inventory",
        "1121",
    )
    assert (cogs.code, cogs.subtype, cogs.gifi_id) == ("5000", "cost_of_sales", "8320")
    with org_context(org):
        event = AuditEvent.objects.get(action="inventory.accounts.provisioned")
        assert [c["code"] for c in event.meta["created"]] == ["1500", "5000"]
        # The first tracked item takes them; the second reuses them and nothing is created.
        first = Item(
            organisation=org,
            code="CH-100",
            name="Chair",
            type=ItemType.TRACKED,
            inventory_account=inventory,
            cogs_account=cogs,
        )
        first.save()
    assert not provisioning.needs_confirmation(org)
    again = provisioning.apply(org)
    assert (again["inventory"].pk, again["cogs"].pk) == (inventory.pk, cogs.pk)
    with org_context(org):
        assert Account.objects.count() == 2
        assert AuditEvent.objects.filter(action="inventory.accounts.provisioned").count() == 1


def test_template_chart_uses_existing_accounts(org: Organisation) -> None:
    load_template(org, "ON")
    proposals = provisioning.preview(org)
    assert {r: (p.action, p.code) for r, p in proposals.items()} == {
        "inventory": ("existing", "1200"),
        "cogs": ("existing", "5000"),
    }
    with org_context(org):
        before = Account.objects.count()
    provisioning.apply(org)
    with org_context(org):
        assert Account.objects.count() == before


def test_taken_code_moves_to_next_free(org: Organisation) -> None:
    with org_context(org):
        Account(
            organisation=org, code="1500", name_i18n={"en-ca": "Prepaids"}, subtype="prepayment"
        ).save()
    assert provisioning.preview(org)["inventory"].code == "1501"
    assert provisioning.apply(org)["inventory"].code == "1501"
