"""R-02-T02 — conversion service: banker's rounding and line-sum reconciliation.

Acceptance (Hypothesis): for any foreign document — lines in cents, a control line for their
total, a rate with up to 10 decimals — the converted lines plus the rounding line equal the
converted total, the journal balances in CAD, every converted line keeps its foreign amount and
the rounding line (no foreign amount) goes to the Rounding account. Plus: half-to-even at the
cent, the classic 3 × 0.01 case, a journal that posts through the engine, the Rounding account
added from the template when missing, and the tax parts converted per component.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.currencies.conversion import (
    convert_line_tax,
    convert_lines,
    convert_parts,
    rounding_account,
    to_base,
)
from numo9.ledger.models import Account, Book, SystemRole
from numo9.ledger.services import post_journal
from numo9.ledger.trial_balance import trial_balance
from numo9.ledger.validation import JournalSpec, LineSpec, TaxPart
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

ZERO = Decimal("0.00")
AR, SALES, ROUNDING = 1, 2, 3


def _sum(lines: list[LineSpec]) -> tuple[Decimal, Decimal]:
    return (
        sum((Decimal(x.debit) for x in lines), ZERO),
        sum((Decimal(x.credit) for x in lines), ZERO),
    )


def document(amounts: list[Decimal]) -> list[LineSpec]:
    """Cr each amount to Sales, Dr their total to AR (the control line, index 0)."""
    total = sum(amounts, ZERO)
    return [
        LineSpec(AR, debit=total),
        *(LineSpec(SALES, credit=amount) for amount in amounts),
    ]


@pytest.mark.parametrize(
    ("amount", "rate", "expected"),
    [
        ("0.01", "0.5", "0.00"),  # 0.005 → the even cent
        ("0.03", "0.5", "0.02"),  # 0.015 → 0.02
        ("0.05", "0.5", "0.02"),  # 0.025 → 0.02
        ("1000.00", "1.3684", "1368.40"),
        ("-0.03", "0.5", "-0.02"),
        ("123.45", "1.0000000001", "123.45"),
    ],
)
def test_to_base_rounds_half_to_even(amount: str, rate: str, expected: str) -> None:
    assert to_base(Decimal(amount), Decimal(rate)) == Decimal(expected)


def test_three_cents_at_one_and_a_half() -> None:
    """0.02 × 3 = 0.06 CAD of lines, but the total USD 0.03 is 0.04 CAD: 0.02 goes to Rounding."""
    lines = convert_lines(
        document([Decimal("0.01")] * 3),
        currency="USD",
        rate=Decimal("1.5"),
        rounding_account=ROUNDING,
        total=0,
    )
    assert lines[0].debit == Decimal("0.04")
    assert [x.credit for x in lines[1:4]] == [Decimal("0.02")] * 3
    rounding = lines[4]
    assert (rounding.account, rounding.debit, rounding.foreign_amount) == (
        ROUNDING,
        Decimal("0.02"),
        None,
    )
    assert _sum(lines)[0] == _sum(lines)[1]


cents = st.integers(min_value=1, max_value=10**9).map(lambda n: Decimal(n).scaleb(-2))
rates = st.integers(min_value=1, max_value=10**11).map(lambda n: Decimal(n).scaleb(-10))


@settings(max_examples=300, deadline=None)
@given(amounts=st.lists(cents, min_size=1, max_size=25), rate=rates)
def test_converted_lines_sum_to_the_converted_total(amounts: list[Decimal], rate: Decimal) -> None:
    lines = convert_lines(
        document(amounts), currency="USD", rate=rate, rounding_account=ROUNDING, total=0
    )
    total = to_base(sum(amounts, ZERO), rate)
    debits, credits = _sum(lines)
    assert debits == credits  # balances in CAD
    assert lines[0].debit == total  # the control line is the converted total
    converted = lines[1 : 1 + len(amounts)]
    rounding = lines[1 + len(amounts) :]
    assert len(rounding) <= 1
    net_rounding = sum((Decimal(x.credit) - Decimal(x.debit) for x in rounding), ZERO)
    assert sum((Decimal(x.credit) for x in converted), ZERO) + net_rounding == total
    for line, amount in zip(converted, amounts, strict=True):
        assert line.credit == to_base(amount, rate)
        assert (line.currency, line.foreign_amount, line.exchange_rate) == ("USD", -amount, rate)
    assert all(x.account == ROUNDING and x.foreign_amount is None for x in rounding)
    # never more than half a cent per converted line
    assert abs(net_rounding) <= Decimal("0.005") * (len(amounts) + 1)


@settings(max_examples=100, deadline=None)
@given(
    debits=st.lists(cents, min_size=1, max_size=8),
    credits=st.lists(cents, min_size=1, max_size=8),
    rate=rates,
)
def test_without_a_control_line_the_imbalance_goes_to_rounding(
    debits: list[Decimal], credits: list[Decimal], rate: Decimal
) -> None:
    # balance the foreign journal first
    gap = sum(debits, ZERO) - sum(credits, ZERO)
    lines = [LineSpec(AR, debit=d) for d in debits] + [LineSpec(SALES, credit=c) for c in credits]
    if gap > 0:
        lines.append(LineSpec(SALES, credit=gap))
    elif gap < 0:
        lines.append(LineSpec(AR, debit=-gap))
    converted = convert_lines(lines, currency="EUR", rate=rate, rounding_account=ROUNDING)
    assert _sum(converted)[0] == _sum(converted)[1]


def test_rounding_is_per_book() -> None:
    lines = [
        LineSpec(AR, debit=Decimal("0.03"), book=Book.ACCOUNTING),
        LineSpec(SALES, credit=Decimal("0.01"), book=Book.ACCOUNTING),
        LineSpec(SALES, credit=Decimal("0.01"), book=Book.ACCOUNTING),
        LineSpec(SALES, credit=Decimal("0.01"), book=Book.ACCOUNTING),
    ]
    converted = convert_lines(
        lines, currency="USD", rate=Decimal("1.5"), rounding_account=ROUNDING, total=0
    )
    assert converted[-1].book == Book.ACCOUNTING


def test_tax_parts_convert_per_component() -> None:
    part = TaxPart(
        component="hst_on",
        kind="hst",
        side="purchase",
        basis=Decimal("100.00"),
        tax=Decimal("13.00"),
        recoverable=Decimal("6.50"),
        non_recoverable=Decimal("6.50"),
    )
    (converted,) = convert_parts((part,), Decimal("1.3333"))
    assert converted.basis == Decimal("133.33")
    assert converted.tax == Decimal("17.33")
    assert converted.recoverable == Decimal("8.67")
    assert converted.recoverable + converted.non_recoverable == converted.tax


@pytest.mark.django_db
class TestWithTheLedger:
    @pytest.fixture
    def org(self) -> Iterator[Organisation]:
        from numo9.orgsettings.service import get_settings

        org = Organisation.objects.create(name="Lakeside Imports Ltd.")
        with org_context(org):
            settings_row = get_settings(org)
            settings_row.physical_province = "ON"
            settings_row.save()
            yield org

    def test_rounding_account_comes_from_the_template(self, org: Organisation) -> None:
        assert not Account.objects.filter(system_role=SystemRole.ROUNDING).exists()
        found = rounding_account(org)
        assert (found.code, found.system_role) == ("6900", SystemRole.ROUNDING)
        assert rounding_account(org).pk == found.pk  # once

    def test_converted_journal_posts_and_balances(self, org: Organisation) -> None:
        from tests.ledger_helpers import account

        ar = account(org, "1100", "Accounts receivable", subtype="current_asset")
        sales = account(org, "4000", "Sales", subtype="revenue")
        lines = [
            LineSpec(ar, debit=Decimal("0.03")),
            LineSpec(sales, credit=Decimal("0.01")),
            LineSpec(sales, credit=Decimal("0.01")),
            LineSpec(sales, credit=Decimal("0.01")),
        ]
        converted = convert_lines(
            lines,
            currency="USD",
            rate=Decimal("1.5"),
            rounding_account=rounding_account(org),
            total=0,
        )
        post_journal(JournalSpec(date=dt.date(2026, 11, 3), lines=converted))
        tb = trial_balance("accounting")
        assert tb.balanced
        assert {row.code: row.balance for row in tb.rows} == {
            "1100": Decimal("0.04"),
            "4000": Decimal("-0.06"),
            "6900": Decimal("0.02"),
        }


def test_convert_line_tax_keeps_claimable_plus_cost() -> None:
    from numo9.tax.calculator import ComponentTax, LineTax

    tax = LineTax(
        None,
        Decimal("100.00"),
        (ComponentTax(None, Decimal("13"), Decimal("13.00"), Decimal("6.50"), Decimal("6.50")),),  # type: ignore[arg-type]
    )
    converted = convert_line_tax(tax, Decimal("1.3333"))
    (part,) = converted.components
    assert converted.net == Decimal("133.33")
    assert part.amount == Decimal("17.33")
    assert part.claimable + part.cost == part.amount
