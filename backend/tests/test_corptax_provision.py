"""G-08-T12 — confirm → provision JE in the accounting book; reconfirm posts the difference only.
Integration: compute → preview → confirm → ledger, through the posting engine."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.provision import ConfirmRefused, confirm, preview
from numo9.corptax.versions import computation_of, compute, staleness
from numo9.ledger.models import JournalEntry, JournalLine
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .corptax_helpers import journal, t2_books

pytestmark = pytest.mark.django_db
D = Decimal
END = dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    t2_books(books)
    return books


def provision_lines(org: Any) -> list[tuple[str, D, D, str, str | None]]:
    with org_context(org):
        rows = JournalLine.objects.filter(entry__source_type="corptax.provision").order_by(
            "entry_id", "line_no"
        )
        return [
            (
                line.account.code,
                line.debit,
                line.credit,
                line.book,
                line.tax_category.key if line.tax_category else None,
            )
            for line in rows.select_related("account", "tax_category")
        ]


def code(call: Any) -> str:
    with pytest.raises(ConfirmRefused) as error:
        call()
    return error.value.code


def test_confirm_posts_the_total_and_preview_matches(org: Any) -> None:
    first = compute(org, 2026)
    total = first.total_tax
    assert total == D("16065.00") + D("4812.16")  # 178,500 × 9 % ; × (3.2×181 + 2.2×184)/365 %
    shown = preview(org, 2026, 1)
    assert shown["amount"] == f"{total:.2f}" and shown["previous_total"] == "0.00"
    confirmed = confirm(org, 2026, number=1, attested=True)
    assert confirmed.status == "confirmed" and confirmed.provision_amount == total
    posted = provision_lines(org)
    assert posted == [
        ("7000", total, D("0.00"), "accounting", "income_tax_expense"),
        ("2150", D("0.00"), total, "accounting", None),
    ]
    expected = [
        (
            line["account"]["code"],
            D(line["debit"]),
            D(line["credit"]),
            line["book"],
            line["category"],
        )
        for line in shown["lines"]
    ]
    assert expected == posted  # preview = posted JE
    with org_context(org):
        entry = JournalEntry.objects.get(source_type="corptax.provision")
    assert entry.date == END and entry.source_id == str(confirmed.public_id)
    computation = computation_of(org, 2026)
    assert computation is not None and staleness(computation) == []
    assert compute(org, 2026).pk == confirmed.pk  # the provision doesn't change the figures


def test_reconfirm_posts_the_difference_only(org: Any) -> None:
    first = compute(org, 2026)
    confirm(org, 2026, number=1, attested=True)
    journal(org, [("1010", "1000.00", "0", "both"), ("4000", "0", "1000.00", "both")])
    assert (
        code(lambda: confirm(org, 2026, number=1, attested=True))
        == "tax.corporate.already_confirmed"
    )
    second = compute(org, 2026)
    difference = second.total_tax - first.total_tax
    assert difference == D("90.00") + D("26.96")
    assert preview(org, 2026, 2)["amount"] == f"{difference:.2f}"
    confirmed = confirm(org, 2026, number=2, attested=True)
    assert confirmed.provision_amount == difference
    posted = provision_lines(org)
    assert posted[2:] == [
        ("7000", difference, D("0.00"), "accounting", "income_tax_expense"),
        ("2150", D("0.00"), difference, "accounting", None),
    ]
    assert sum((dr - cr for c, dr, cr, _b, _k in posted if c == "7000"), D(0)) == second.total_tax
    # tax went down: the sides swap
    journal(org, [("6080", "2000.00", "0", "both"), ("1010", "0", "2000.00", "both")])
    third = compute(org, 2026)
    confirm(org, 2026, number=3, attested=True)
    down = third.total_tax - second.total_tax
    assert down < 0
    assert provision_lines(org)[4:] == [
        ("7000", D("0.00"), -down, "accounting", "income_tax_expense"),
        ("2150", -down, D("0.00"), "accounting", None),
    ]


def test_nothing_to_post_when_the_total_is_unchanged(org: Any) -> None:
    compute(org, 2026)
    confirm(org, 2026, number=1, attested=True)
    from numo9.corptax.payments import add_payment

    add_payment(org, 2026, paid_on=dt.date(2026, 6, 30), amount=D("5000.00"))
    second = compute(org, 2026)
    assert second.number == 2 and second.total_tax == D("20877.16")
    assert second.balance == D("15877.16")
    assert preview(org, 2026, 2)["posts_nothing"] is True
    confirmed = confirm(org, 2026, number=2, attested=True)
    assert confirmed.provision_journal is None and confirmed.provision_amount == D("0.00")
    assert len(provision_lines(org)) == 2


def test_refusals(org: Any) -> None:
    from .depreciation_helpers import lock

    assert code(lambda: confirm(org, 2026, number=1, attested=True)) == "tax.corporate.not_found"
    compute(org, 2026)
    assert code(lambda: confirm(org, 2026, number=1)) == "tax.corporate.attestation_required"
    assert code(lambda: confirm(org, 2026, number=7, attested=True)) == "tax.corporate.not_latest"
    journal(org, [("1010", "1.00", "0", "both"), ("4000", "0", "1.00", "both")])
    assert code(lambda: confirm(org, 2026, number=1, attested=True)) == "tax.corporate.stale"
    compute(org, 2026)
    lock(org, END)
    computation = computation_of(org, 2026)
    assert computation is not None
    compute(org, 2026)  # the lock date is a settings change: recompute first
    with pytest.raises(ConfirmRefused) as error:
        confirm(org, 2026, number=2, attested=True)
    assert error.value.code == "tax.corporate.locked"
    assert "31 Dec 2026" in error.value.message and "General ledger" in error.value.message
    assert provision_lines(org) == []
