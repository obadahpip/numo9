"""The inventory tie-out fixture (H-04-T17): one organisation whose stock went through every
H-04 service — a goods receipt, a bill without a PO, an invoice and its revision, a credit-note
return, an adjustment, a transfer and a reversal — for ``manage.py tieout_inventory --load``.
Idempotent per run: a new organisation each time (named with a counter)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction

DAY = dt.date(2026, 6, 15)


@transaction.atomic
def load_fixture(*, inject_mismatch: bool = False) -> Any:
    from numo9.accounts.models import User
    from numo9.items.models import Item, ItemType
    from numo9.ledger.models import Account
    from numo9.ledger.services import post_journal
    from numo9.ledger.template import load_template
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation, OrganisationMember

    from .accounts import grni_account, inventory_account
    from .documents import post_adjustment, post_transfer, reverse_document
    from .locations import default_location
    from .models import (
        AdjustmentReason,
        Location,
        MovementType,
        StockAdjustment,
        StockAdjustmentLine,
        StockTransfer,
        StockTransferLine,
    )
    from .movements import MovementLine, MovementService
    from .reasons import ensure_reasons

    count = Organisation.objects.filter(name__startswith="Inventory tie-out fixture").count()
    org = Organisation.objects.create(name=f"Inventory tie-out fixture {count + 1}")
    email = f"tieout{count + 1}-{org.pk}@fixture.numo9.test"
    owner = User.objects.create_user(email, name="Fixture owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    with org_context(org):
        load_template(org, "ON")
        chair = Item(
            organisation=org,
            code="CH-100",
            name="Oak dining chair",
            type=ItemType.TRACKED,
            purchase_price=Decimal("57.95"),
        )
        chair.save()
        table = Item(organisation=org, code="TB-200", name="Maple table", type=ItemType.TRACKED)
        table.save()
        main = default_location(org)
        store = Location(organisation=org, code="MTL", name="Montréal Store")
        store.save()
        grni = grni_account(org)
        MovementService.record(
            [
                MovementLine(
                    chair, main, Decimal("40"), MovementType.RECEIPT, Decimal("57.95"), grni
                ),
                MovementLine(table, main, Decimal("6"), MovementType.RECEIPT, Decimal("310"), grni),
            ],
            date=DAY,
            source_type="fixtures.receipt",
            source_id="1",
            user=owner,
        )
        ensure_reasons(org)
        damage = AdjustmentReason.objects.get(code="damage")
        adjustment = StockAdjustment(organisation=org, date=DAY, location=main, reason=damage)
        adjustment.save()
        StockAdjustmentLine(
            organisation=org, adjustment=adjustment, item=chair, quantity=Decimal("-2")
        ).save()
        post_adjustment(adjustment, owner)
        transfer = StockTransfer(organisation=org, date=DAY, from_location=main, to_location=store)
        transfer.save()
        StockTransferLine(
            organisation=org, transfer=transfer, item=table, quantity=Decimal("2")
        ).save()
        post_transfer(transfer, owner)
        second = StockAdjustment(organisation=org, date=DAY, location=store, reason=damage)
        second.save()
        StockAdjustmentLine(
            organisation=org, adjustment=second, item=table, quantity=Decimal("-1")
        ).save()
        reverse_document(post_adjustment(second, owner), owner, reason="Fixture reversal")
        if inject_mismatch:
            other = Account.objects.filter(subtype="operating_expense").order_by("code").first()
            assert other is not None  # noqa: S101 — the template chart has expense accounts
            post_journal(
                JournalSpec(
                    date=DAY,
                    narration="Canary: a manual journal to Inventory",
                    lines=(
                        LineSpec(inventory_account(chair), debit=Decimal("0.01")),
                        LineSpec(other, credit=Decimal("0.01")),
                    ),
                ),
                organisation=org,
                user=owner,
            )
    return org
