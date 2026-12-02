"""Books for the inventory analytics tests (H-09): the D-03a sales books (Ontario, template chart,
HST) with an owner, tracked stock received at known costs, a service and a category, and builders
for approved invoices, revisions, voids and credit notes with items."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.inventory.accounts import grni_account
from numo9.inventory.locations import default_location
from numo9.inventory.models import MovementType
from numo9.inventory.movements import MovementLine, MovementService
from numo9.items.models import Item, ItemCategory, ItemType
from numo9.sales.credit_notes import approve as approve_note
from numo9.sales.credit_notes import recalculate as recalculate_note
from numo9.sales.models import CreditNote, CreditNoteLine, Invoice, InvoiceLine
from numo9.sales.posting import approve, recalculate, void
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.inventory_helpers import tracked_item
from tests.journal_helpers import people
from tests.sales_helpers import sales_books

D = Decimal
HST = "sales.ON.standard"
OPENING = dt.date(2026, 1, 2)


def receive(books: dict[str, Any], item: Item, qty: str, cost: str, day: dt.date = OPENING) -> None:
    org = books["org"]
    with org_context(org):
        MovementService.record(
            [
                MovementLine(
                    item, default_location(org), D(qty), MovementType.RECEIPT, D(cost),
                    grni_account(org),
                )
            ],
            date=day,
            source_type="tests.opening",
            source_id=f"{item.code}-{day.isoformat()}",
            user=books["owner"],
        )  # fmt: skip


def analytics_books(
    name: str = "Maple & Pine Supply Co.", *, with_people: bool = True
) -> dict[str, Any]:
    """Sales books with: chair (tracked, 1,000 at 5.00), table (tracked, 200 at 40.00), lamp
    (tracked, 200 at 12.00), install (a service) and stain (untracked goods); chair and table in
    the category Furniture."""
    books = sales_books(name)
    org = books["org"]
    if with_people:
        books.update(people(org))
    else:  # several organisations in one test: an owner of its own (people() has fixed e-mails)
        from numo9.accounts.models import User
        from numo9.tenancy.models import OrganisationMember

        owner = User.objects.create_user(f"owner-{org.pk}@example.com", name="Owner")
        OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
        books["owner"] = owner
    with org_context(org):
        furniture = ItemCategory(organisation=org, name="Furniture")
        furniture.save()
        books["furniture"] = furniture
    books["chair"] = tracked_item(org, "CH-100", name="Oak dining chair", category=furniture)
    books["table"] = tracked_item(org, "TB-200", name="Oak table", category=furniture)
    books["lamp"] = tracked_item(org, "LMP-30", name="Brass floor lamp")
    with org_context(org):
        for key, code, label, kind in (
            ("install", "INST", "Assembly service", ItemType.SERVICE),
            ("stain", "PT-500", "Wood stain", ItemType.UNTRACKED),
        ):
            item = Item(organisation=org, code=code, name=label, type=kind)
            item.save()
            books[key] = item
        books["main"] = default_location(org)
    receive(books, books["chair"], "1000", "5")
    receive(books, books["table"], "200", "40")
    receive(books, books["lamp"], "200", "12")
    return books


Line = tuple[str | None, str, str]  # (item key or None for a free-text line, quantity, price)


def _lines(
    books: dict[str, Any], document: Any, model: Any, lines: list[Line], day: dt.date
) -> None:
    org = books["org"]
    for position, (key, quantity, price) in enumerate(lines):
        model(
            organisation=org,
            document=document,
            position=position,
            description=f"Line {position + 1}",
            item=books[key] if key else None,
            quantity=D(quantity),
            unit_price=D(price),
            account=books["revenue"],
            tax_code=code_for(HST, "sales", day, org),
        ).save()


def sell(
    books: dict[str, Any],
    lines: list[Line],
    day: dt.date,
    *,
    customer: str = "ON",
    **fields: Any,
) -> Invoice:
    """An approved invoice of ``lines`` dated ``day``."""
    org = books["org"]
    with org_context(org):
        invoice = Invoice(
            organisation=org, contact=books["customers"][customer], date=day, **fields
        )
        invoice.save()
        _lines(books, invoice, InvoiceLine, lines, day)
        recalculate(invoice)
    return approve(invoice, books["owner"])


def revised(
    books: dict[str, Any],
    invoice: Invoice,
    *,
    quantities: dict[int, str] | None = None,
    day: dt.date | None = None,
) -> Any:
    """Revise ``invoice``: line index → new quantity, optionally a new date."""
    with org_context(books["org"]):
        invoice.refresh_from_db()
        draft = build_revision(invoice)
    for index, qty in (quantities or {}).items():
        draft.lines[index]["quantity"] = D(qty)
    if day is not None:
        draft.header["date"] = day
        draft.header["due_date"] = day + dt.timedelta(days=30)
    draft.reason = "Corrected quantities"
    revision = revise(invoice, draft, books["owner"])
    with org_context(books["org"]):
        invoice.refresh_from_db()
    return revision


def voided(books: dict[str, Any], invoice: Invoice, day: dt.date | None = None) -> Invoice:
    with org_context(books["org"]):
        invoice.refresh_from_db()
    return void(invoice, books["owner"], date=day)


def credit(
    books: dict[str, Any],
    lines: list[Line],
    day: dt.date,
    *,
    invoice: Invoice | None = None,
    returned: bool = True,
    customer: str = "ON",
) -> CreditNote:
    """An approved credit note; tracked lines go back to the main location when ``returned``."""
    from numo9.inventory.sales_hooks import set_returns

    org = books["org"]
    with org_context(org):
        note = CreditNote(
            organisation=org, contact=books["customers"][customer], date=day, invoice=invoice
        )
        note.save()
        _lines(books, note, CreditNoteLine, lines, day)
        recalculate_note(note)
        if returned:
            tracked = [line for line in note.lines.all() if line.item and line.item.is_tracked]
            if tracked:
                set_returns(note, dict.fromkeys(tracked, books["main"]))
    return approve_note(note, books["owner"])


NOV = (dt.date(2026, 11, 1), dt.date(2026, 11, 30))


def ranking_books(**kwargs: Any) -> dict[str, Any]:
    """The ranking fixture (H-09-T06): October (the comparison period of November) and November.

    October: chair 10 × 20, table 1 × 150, lamp 10 × 30, install 1 × 50.
    November: ON — chair 20 × 20, table 2 × 150, install 4 × 50; BC (Wholesale price list) —
    lamp 3 × 30, chair 5 × 20, stain 10 × 10; a credit note returns 1 table (− 150).

    November by revenue: chair 500, install 200, table 150, stain 100, lamp 90 (total 1,040);
    COGS chair 125, table 40, lamp 36."""
    from numo9.items.models import ContactPriceList, PriceList

    books = analytics_books(**kwargs)
    org = books["org"]
    with org_context(org):
        wholesale = PriceList(organisation=org, name="Wholesale")
        wholesale.save()
        ContactPriceList(
            organisation=org, contact=books["customers"]["BC"], price_list=wholesale
        ).save()
        books["wholesale"] = wholesale
    sell(
        books,
        [
            ("chair", "10", "20"),
            ("table", "1", "150"),
            ("lamp", "10", "30"),
            ("install", "1", "50"),
        ],
        dt.date(2026, 10, 10),
    )
    books["nov_on"] = sell(
        books,
        [("chair", "20", "20"), ("table", "2", "150"), ("install", "4", "50")],
        dt.date(2026, 11, 5),
    )
    books["nov_bc"] = sell(
        books,
        [("lamp", "3", "30"), ("chair", "5", "20"), ("stain", "10", "10")],
        dt.date(2026, 11, 12),
        customer="BC",
    )
    credit(books, [("table", "1", "150")], dt.date(2026, 11, 20), invoice=books["nov_on"])
    return books
