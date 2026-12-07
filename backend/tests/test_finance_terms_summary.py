"""FN-04-T03 — the payment term's summary sentence (numo9.contacts.terms_summary).

Acceptance: fixture terms produce the expected sentence — the plan's example "2 % off if paid
within 10 days, otherwise due in 30 days; 1.5 % per month interest after 15 days' grace" — for
every due-date type and interest option, in English and in French (fr_CA catalogue, French
decimal comma). The frontend's ICU version is tested with the same fixtures (Vitest).
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from numo9.contacts.terms_summary import summary

D = Decimal


def term(terms_type: str = "days_after_document", days: int = 30, **fields: Any) -> Any:
    values: dict[str, Any] = {
        "terms_type": terms_type,
        "days": days,
        "discount_pct": D("0"),
        "discount_days": 0,
        "late_interest_pct": D("0"),
        "late_interest_period": "year",
        "late_interest_method": "simple",
        "late_interest_grace_days": 0,
        "late_interest_minimum": D("0.00"),
    }
    values.update(fields)
    return SimpleNamespace(**values)


TWO_TEN = term(
    discount_pct=D("2.00"),
    discount_days=10,
    late_interest_pct=D("1.500"),
    late_interest_period="month",
    late_interest_grace_days=15,
)


def test_the_plans_example() -> None:
    assert summary(TWO_TEN, "en-ca") == (
        "2 % off if paid within 10 days, otherwise due in 30 days; "
        "1.5 % per month interest after 15 days' grace"
    )


def test_the_plans_example_in_french() -> None:
    assert summary(TWO_TEN, "fr-ca") == (
        "Escompte de 2 % si payé dans les 10 jours, sinon payable dans les 30 jours; "
        "intérêts de 1,5 % par mois après un délai de grâce de 15 jours"
    )


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        (term(days=0), "Due on receipt"),
        (term(), "Due in 30 days"),
        (term(days=1), "Due in 1 day"),
        (term("days_after_month_end", 0), "Due at the end of the month"),
        (term("days_after_month_end", 10), "Due 10 days after the end of the month"),
        (term("day_of_following_month", 15), "Due on the 15th of the following month"),
        (term("day_of_following_month", 1), "Due on the 1st of the following month"),
        (term("day_of_following_month", 11), "Due on the 11th of the following month"),
        (term("day_of_current_month", 22), "Due on the 22nd of the month"),
        (term("day_of_current_month", 3), "Due on the 3rd of the month"),
        (
            term(
                late_interest_pct=D("18.000"),
                late_interest_method="compound",
                late_interest_minimum=D("10.00"),
            ),
            "Due in 30 days; 18 % per year interest, compounded, minimum 10.00",
        ),
        (
            term(
                late_interest_pct=D("2"), late_interest_period="month", late_interest_grace_days=1
            ),
            "Due in 30 days; 2 % per month interest after 1 day's grace",
        ),
        (term(discount_pct=D("2.00"), discount_days=0), "Due in 30 days"),
        (term(late_interest_grace_days=15), "Due in 30 days"),  # no rate, no interest piece
    ],
)
def test_sentences_per_fixture(fixture: Any, expected: str) -> None:
    assert summary(fixture, "en-ca") == expected


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        (term("day_of_following_month", 1), "Payable le 1er du mois suivant"),
        (term("days_after_month_end", 0), "Payable à la fin du mois"),
        (
            term(
                late_interest_pct=D("18"),
                late_interest_method="compound",
                late_interest_minimum=D("10"),
            ),
            "Payable dans les 30 jours; intérêts de 18 % par année, composés, minimum de 10,00",
        ),
    ],
)
def test_french_sentences(fixture: Any, expected: str) -> None:
    assert summary(fixture, "fr-ca") == expected


@pytest.mark.django_db
def test_a_seeded_term_reads_the_same() -> None:
    from numo9.contacts.models import PaymentTerm
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation

    org = Organisation.objects.create(name="Maple Leaf Supply Ltd.")
    with org_context(org):
        seeded = PaymentTerm.objects.get(code="2_10_net_30")
    assert summary(seeded, "en-ca") == "2 % off if paid within 10 days, otherwise due in 30 days"
