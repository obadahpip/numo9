"""I-05-T08 — the sale's invoice or receive money as the disposal's proceeds: the clearing account
nets to 0; a document is the proceeds of one disposal only."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.disposals import (
    DisposalRefused,
    DisposalRequest,
    open_proceeds,
    post_disposal,
    preview,
    reverse_disposal,
)
from numo9.banking.services import create_bank_account
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.ledger.balances import balances
from numo9.sales.models import Invoice, InvoiceLine
from numo9.sales.posting import approve, recalculate
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context

from .asset_helpers import account
from .depreciation_helpers import registered_asset
from .journal_helpers import people
from .sales_helpers import sales_books

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 11, 20)
TODAY = dt.date(2026, 12, 31)


@pytest.fixture
def made() -> dict[str, Any]:
    books = sales_books("Used Gear Ltd.")
    books.update(people(books["org"]))
    org = books["org"]
    books["desk"] = registered_asset(org)
    books["chair"] = registered_asset(org, name="Chairs", cost=D("2400.00"))
    books["clearing"] = account(org, "2320")
    books["bank"] = create_bank_account(org, type="chequing", display_name="TD Chequing")
    return books


def sale_invoice(made: dict[str, Any], amount: str, *, to_clearing: bool = True) -> Invoice:
    """An approved invoice selling the used asset for ``amount`` + HST."""
    org = made["org"]
    with org_context(org):
        invoice = Invoice(organisation=org, contact=made["customers"]["ON"], date=DAY)
        invoice.save()
        InvoiceLine(
            organisation=org,
            document=invoice,
            position=0,
            description="Used reception desk",
            quantity=D("1"),
            unit_price=D(amount),
            account=made["clearing"] if to_clearing else made["revenue"],
            tax_code=code_for("sales.ON.standard", "sales", DAY, org),
        ).save()
        recalculate(invoice)
    return approve(invoice, made["owner"])


def receipt(made: dict[str, Any], amount: str) -> Any:
    return record_bank_transaction(
        MoneySpec(
            "receive",
            made["bank"],
            DAY,
            [MoneyLine(made["clearing"], D(amount), description="Chairs sold for cash")],
            tax_mode="no_tax",
        ),
        user=made["owner"],
    )


def clearing_balance(made: dict[str, Any], book: str = "accounting") -> D:
    with org_context(made["org"]):
        found = balances(book, organisation=made["org"], accounts=[made["clearing"].pk])
    return found.get(made["clearing"].pk, D("0.00"))


def test_invoice_as_proceeds_nets_the_clearing_account(made: dict[str, Any]) -> None:
    invoice = sale_invoice(made, "8000.00")
    assert clearing_balance(made) == D("-8000.00")  # the invoice credits clearing
    assert [item.amount for item in open_proceeds(made["org"])] == [D("8000.00")]
    request = DisposalRequest(disposal_date=DAY, invoice=invoice)  # proceeds left empty
    shown = preview(made["org"], made["desk"], request, today=TODAY)
    assert shown.proceeds.amount == shown.book.proceeds == D("8000.00")
    disposal = post_disposal(made["org"], made["desk"], request, today=TODAY)
    assert disposal.invoice_id == invoice.pk and disposal.proceeds == D("8000.00")
    assert clearing_balance(made) == clearing_balance(made, "tax") == D("0.00")
    assert open_proceeds(made["org"]) == []


def test_receive_money_as_proceeds_nets_the_clearing_account(made: dict[str, Any]) -> None:
    cash = receipt(made, "1500.00")
    request = DisposalRequest(disposal_date=DAY, proceeds=D("1500.00"), bank_transaction=cash)
    disposal = post_disposal(made["org"], made["chair"], request, today=TODAY)
    assert disposal.bank_transaction_id == cash.pk
    assert disposal.gain_loss == D("1500.00") - (D("2400.00") - D("142.86"))
    assert clearing_balance(made) == D("0.00")


def test_link_refusals_name_the_document(made: dict[str, Any]) -> None:
    elsewhere = sale_invoice(made, "500.00", to_clearing=False)
    with pytest.raises(DisposalRefused) as not_clearing:
        preview(made["org"], made["desk"], DisposalRequest(DAY, invoice=elsewhere), today=TODAY)
    error = not_clearing.value.error_dict["invoice"][0]
    assert error.code == "assets.disposal.link_not_clearing"
    assert f"Invoice {elsewhere.number}" in error.messages[0]

    cash = receipt(made, "1500.00")
    with pytest.raises(DisposalRefused) as amount:
        preview(
            made["org"],
            made["chair"],
            DisposalRequest(DAY, proceeds=D("1400.00"), bank_transaction=cash),
            today=TODAY,
        )
    assert amount.value.error_dict["proceeds"][0].code == "assets.disposal.link_amount"
    invoice = sale_invoice(made, "8000.00")
    with pytest.raises(DisposalRefused) as both:
        preview(
            made["org"],
            made["chair"],
            DisposalRequest(DAY, invoice=invoice, bank_transaction=cash),
            today=TODAY,
        )
    assert both.value.error_dict["invoice"][0].code == "assets.disposal.one_link"

    first = post_disposal(
        made["org"], made["chair"], DisposalRequest(DAY, bank_transaction=cash), today=TODAY
    )
    with pytest.raises(DisposalRefused) as taken:
        preview(made["org"], made["desk"], DisposalRequest(DAY, bank_transaction=cash), today=TODAY)
    assert taken.value.error_dict["bank_transaction"][0].code == "assets.disposal.link_taken"
    # Reversing the disposal frees the receipt again.
    reverse_disposal(first, reason="Linked to the wrong asset")
    assert clearing_balance(made) == D("-9500.00")  # the receipt and the invoice wait
    again = post_disposal(
        made["org"], made["desk"], DisposalRequest(DAY, bank_transaction=cash), today=TODAY
    )
    assert again.proceeds == D("1500.00")
