"""I-05-T04 — book gain or loss and the disposal journal (full and partial): the fixture sale and
scrap figures, a journal balanced in each book, the accounts it posts to."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from numo9.assets.disposals import (
    DisposalAccounts,
    book_figures,
    disposal_accounts,
    journal_spec,
    tax_figures,
)
from numo9.ledger.models import Account
from numo9.ledger.validation import validate_journal
from numo9.tenancy.context import org_context

from .asset_helpers import account, org_with_chart
from .depreciation_helpers import registered_asset

D = Decimal
DAY = dt.date(2026, 11, 20)


def lines_of(spec: Any) -> list[tuple[Any, D, D, str]]:
    return [(line.account, line.debit, line.credit, line.book) for line in spec.lines]


def per_book(spec: Any) -> dict[str, tuple[D, D]]:
    totals: dict[str, list[D]] = {"accounting": [D(0), D(0)], "tax": [D(0), D(0)]}
    for line in spec.lines:
        books = ("accounting", "tax") if line.book == "both" else (line.book,)
        for book in books:
            totals[book][0] += line.debit
            totals[book][1] += line.credit
    return {book: (d, c) for book, (d, c) in totals.items()}


# ---- figures (pure) ------------------------------------------------------------------------------


def test_sale_at_a_gain_sale_at_a_loss_and_scrap() -> None:
    # Desk 10,000.00 amortized 595.24 to 20 Nov 2026.
    gain = book_figures(cost_before=D("10000"), accum_before=D("595.24"), proceeds=D("9600"))
    loss = book_figures(cost_before=D("10000"), accum_before=D("595.24"), proceeds=D("8000"))
    scrap = book_figures(cost_before=D("10000"), accum_before=D("595.24"), proceeds=D("0"))
    assert (gain.cost_disposed, gain.accum_disposed, gain.nbv) == (
        D("10000.00"),
        D("595.24"),
        D("9404.76"),
    )
    assert gain.gain_loss == D("195.24")
    assert loss.gain_loss == D("-1404.76")
    assert scrap.gain_loss == D("-9404.76")
    assert gain.is_full and gain.cost_after == gain.accum_after == D("0.00")


def test_partial_disposal_takes_the_share_of_cost_and_accumulated() -> None:
    part = book_figures(
        cost_before=D("10000"), accum_before=D("595.24"), proceeds=D("3000"), cost_pct=D("40")
    )
    assert (part.cost_disposed, part.accum_disposed, part.nbv) == (
        D("4000.00"),
        D("238.10"),
        D("3761.90"),
    )
    assert part.gain_loss == D("-761.90") and not part.is_full
    assert (part.cost_after, part.accum_after) == (D("6000.00"), D("357.14"))


def test_zero_nbv_asset_has_no_gain_unless_sold() -> None:
    nothing = book_figures(cost_before=D("600"), accum_before=D("600"), proceeds=D("0"))
    sold = book_figures(cost_before=D("600"), accum_before=D("600"), proceeds=D("50"))
    assert nothing.nbv == nothing.gain_loss == D("0.00")
    assert sold.gain_loss == D("50.00")


def test_tax_figures_lesser_of_proceeds_and_capital_cost() -> None:
    below = tax_figures(D("10000"), D("9600"))
    above = tax_figures(D("10000"), D("12000"))
    assert (below.disposition, below.capital_gain, below.accumulated_cca) == (
        D("9600.00"),
        D("0.00"),
        D("400.00"),
    )
    assert (above.disposition, above.capital_gain, above.accumulated_cca) == (
        D("10000.00"),
        D("2000.00"),
        D("0.00"),
    )


class _Asset:
    def __str__(self) -> str:
        return "FA-0001 · Desk"


ACCOUNTS = DisposalAccounts(
    cost=1620, accumulated=1621, expense=6500, clearing=2320, gain_loss=4510, accumulated_cca=1790
)

amounts = st.decimals(min_value=D("0"), max_value=D("1000000"), places=2)


@given(
    cost=st.decimals(min_value=D("0.01"), max_value=D("1000000"), places=2),
    accumulated_share=st.decimals(min_value=D("0"), max_value=D("1"), places=4),
    catch_share=st.decimals(min_value=D("0"), max_value=D("1"), places=4),
    proceeds=amounts,
    pct=st.decimals(min_value=D("0.01"), max_value=D("100"), places=2),
)
def test_the_journal_balances_in_each_book(
    cost: D, accumulated_share: D, catch_share: D, proceeds: D, pct: D
) -> None:
    accum = (cost * accumulated_share).quantize(D("0.01"))
    catch = (accum * catch_share).quantize(D("0.01"))
    book = book_figures(
        cost_before=cost, accum_before=accum, proceeds=proceeds, cost_pct=pct, catch_up=catch
    )
    tax = tax_figures(book.cost_disposed, book.proceeds)
    spec = journal_spec(
        asset=_Asset(),  # type: ignore[arg-type]
        disposal_date=DAY,
        book=book,
        tax=tax,
        accounts=ACCOUNTS,
    )
    totals = per_book(spec)
    assert totals["accounting"][0] == totals["accounting"][1]
    assert totals["tax"][0] == totals["tax"][1]
    assert book.gain_loss == book.proceeds - (book.cost_disposed - book.accum_disposed)
    assert D(0) <= tax.disposition <= min(tax.proceeds, tax.capital_cost)


# ---- the journal against a real chart -----------------------------------------------------------


@pytest.mark.django_db
def test_sale_journal_lines_and_both_books() -> None:
    org = org_with_chart()
    desk = registered_asset(org)
    book = book_figures(
        cost_before=D("10000"), accum_before=D("595.24"), proceeds=D("8000"), catch_up=D("357.14")
    )
    accounts = disposal_accounts(org, desk.asset_type)
    spec = journal_spec(
        asset=desk,
        disposal_date=DAY,
        book=book,
        tax=tax_figures(book.cost_disposed, book.proceeds),
        accounts=accounts,
    )
    with org_context(org):
        checked = validate_journal(spec, org)
    assert checked.book_scope == "both"
    assert checked.totals["accounting"] == (D("10357.14"), D("10357.14"))
    assert checked.totals["tax"] == (D("10000.00"), D("10000.00"))
    assert [(line.account.code, line.debit, line.credit, line.book) for line in checked.lines] == [
        ("6500", D("357.14"), D("0.00"), "accounting"),  # catch-up first
        ("1621", D("0.00"), D("357.14"), "accounting"),
        ("1621", D("595.24"), D("0.00"), "accounting"),  # accumulated removed
        ("2320", D("8000.00"), D("0.00"), "both"),  # proceeds clearing
        ("1620", D("0.00"), D("10000.00"), "both"),  # cost removed
        ("4510", D("1404.76"), D("0.00"), "accounting"),  # loss
        ("1790", D("2000.00"), D("0.00"), "tax"),  # cost above the disposition
    ]
    assert spec.type == "asset_disposal" and spec.source_type == "assets.disposal"


@pytest.mark.django_db
def test_scrap_partial_and_capital_gain_journals() -> None:
    org = org_with_chart()
    desk = registered_asset(org)
    accounts = disposal_accounts(org, desk.asset_type)

    def checked(proceeds: str, pct: str = "100") -> Any:
        book = book_figures(
            cost_before=D("10000"),
            accum_before=D("595.24"),
            proceeds=D(proceeds),
            cost_pct=D(pct),
        )
        spec = journal_spec(
            asset=desk,
            disposal_date=DAY,
            book=book,
            tax=tax_figures(book.cost_disposed, book.proceeds),
            accounts=accounts,
        )
        with org_context(org):
            return [
                (line.account.code, line.debit, line.credit, line.book)
                for line in validate_journal(spec, org).lines
            ]

    assert checked("0") == [  # scrap: no proceeds line
        ("1621", D("595.24"), D("0.00"), "accounting"),
        ("1620", D("0.00"), D("10000.00"), "both"),
        ("4510", D("9404.76"), D("0.00"), "accounting"),
        ("1790", D("10000.00"), D("0.00"), "tax"),
    ]
    assert checked("3000", "40") == [  # 40 % sold for 3,000.00
        ("1621", D("238.10"), D("0.00"), "accounting"),
        ("2320", D("3000.00"), D("0.00"), "both"),
        ("1620", D("0.00"), D("4000.00"), "both"),
        ("4510", D("761.90"), D("0.00"), "accounting"),
        ("1790", D("1000.00"), D("0.00"), "tax"),
    ]
    assert checked("12000") == [  # above cost: book gain, capital gain in the tax book
        ("1621", D("595.24"), D("0.00"), "accounting"),
        ("2320", D("12000.00"), D("0.00"), "both"),
        ("1620", D("0.00"), D("10000.00"), "both"),
        ("4510", D("0.00"), D("2595.24"), "accounting"),
        ("4510", D("0.00"), D("2000.00"), "tax"),
    ]


@pytest.mark.django_db
def test_disposal_accounts_adopt_the_template_account_or_add_it() -> None:
    org = org_with_chart()
    with org_context(org):  # an older chart: 4510 without its role, no 2320
        Account._base_manager.filter(organisation=org, template_ref="ca_v1:4510").update(
            system_role=""
        )
        Account._base_manager.filter(organisation=org, template_ref="ca_v1:2320").delete()
    desk = registered_asset(org)
    accounts = disposal_accounts(org, desk.asset_type)
    assert accounts.gain_loss.pk == account(org, "4510").pk
    assert accounts.gain_loss.system_role == "disposal_gain_loss"
    assert (accounts.clearing.code, accounts.clearing.system_role) == ("2320", "disposal_clearing")
    assert (accounts.accumulated_cca.code, accounts.cost.code) == ("1790", "1620")
    again = disposal_accounts(org, desk.asset_type)
    assert again.clearing.pk == accounts.clearing.pk and again.gain_loss.pk == accounts.gain_loss.pk
