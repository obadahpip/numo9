"""N-06-T05 — character transliteration and validation (field lengths, numeric fields).

Acceptance: accented names transliterated (Hélène Côté → Helene Cote in the file). Also:
ligatures and special letters spelled out, characters outside the bank set replaced, upper case
option, every originator and payment check with its code (and every problem reported, not only
the first), a cross reference never cut, the file refused before anything is written.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from numo9.eft import cpa005
from numo9.eft.charset import check, check_payment, check_settings, transliterate
from numo9.eft.cpa005 import InvalidInput
from tests.test_eft_cpa005 import CREATED, SETTINGS, deposit


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Hélène Côté", "Helene Cote"),
        ("François Bélanger-Ouellet", "Francois Belanger-Ouellet"),
        ("Société Bois Nord", "Societe Bois Nord"),
        ("Zoë Ñúñez", "Zoe Nunez"),
        ("Œuvres d’Ève", "OEuvres d'Eve"),
        ("Æsa Strauß", "AEsa Strauss"),
        ("Søren Łukasz Đorđe", "Soren Lukasz Dorde"),
        ("Þórunn", "THorunn"),
        ("Café — Bar “Chez Nous”", "Cafe - Bar Chez Nous"),
        ("Maple & Pine Supply Co. (Ont.) #2", "Maple & Pine Supply Co. (Ont.) #2"),
        ("a@b; c\tvalue​😀", "a b c value"),
        ("  lots   of   space  ", "lots of space"),
        (None, ""),
    ],
)
def test_transliteration(value: str | None, expected: str) -> None:
    assert transliterate(value) == expected


def test_upper_case_option() -> None:
    assert transliterate("Hélène Côté", upper=True) == "HELENE COTE"
    upper = replace(SETTINGS, uppercase=True)
    seg = cpa005.segment(upper, deposit(1, "1.00", "Hélène Côté"))
    assert seg[80:110] == "HELENE COTE".ljust(30) and seg[65:80] == "MAPLE PINE     "
    assert seg[110:140] == "MAPLE & PINE SUPPLY CO.".ljust(30)


def test_accented_names_reach_the_file_transliterated() -> None:
    content = cpa005.build_file(
        SETTINGS,
        1,
        CREATED,
        [deposit(1, "1500.00", "Hélène Côté"), deposit(2, "980.10", "Jérôme Lévesque-Ouellette")],
    )
    content.decode("ascii")  # pure ASCII
    c = content.split(b"\r\n")[1].decode("ascii")
    assert c[24 + 80 : 24 + 110] == "Helene Cote".ljust(30)
    assert c[264 + 80 : 264 + 110] == "Jerome Levesque-Ouellette".ljust(30)


def test_long_names_are_cut_to_the_field() -> None:
    seg = cpa005.segment(SETTINGS, deposit(1, "1.00", "Marie-Ève Bouchard-Tremblay de la Vallée"))
    assert seg[80:110] == "Marie-Eve Bouchard-Tremblay de"


def test_valid_inputs_have_no_problem() -> None:
    assert check(SETTINGS, [deposit(1, "1.00", "Maya Chen")], CREATED) == []


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("originator_id", "MPS-12345", "eft.originator.originator_id"),
        ("data_centre", "310", "eft.originator.data_centre"),
        ("return_institution", "03", "eft.originator.return_institution"),
        ("return_transit", "0123A", "eft.originator.return_transit"),
        ("return_account", "1234567890123", "eft.originator.return_account"),
        ("transaction_code", "2000", "eft.originator.transaction_code"),
        ("short_name", "@@@", "eft.field.blank"),
        ("long_name", "", "eft.field.blank"),
    ],
)
def test_originator_checks(field: str, value: Any, code: str) -> None:
    found = check_settings(replace(SETTINGS, **{field: value}))
    assert [(p.field, p.code) for p in found] == [(field, code)]
    assert found[0].index is None and found[0].text()


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("amount", Decimal("0.00"), "eft.amount.range"),
        ("amount", Decimal("100000000.00"), "eft.amount.range"),
        ("institution", "04", "eft.payment.institution"),
        ("transit", "1234", "eft.payment.transit"),
        ("account", "12-34567", "eft.payment.account"),
        ("account", "1234567890123", "eft.payment.account"),
        ("account", "", "eft.payment.account"),
        ("payee_name", "😀 @", "eft.field.blank"),
        ("cross_reference", "2026-25-E0001-EXTRA-LONG", "eft.field.too_long"),
        ("transaction_code", "20", "eft.payment.transaction_code"),
        ("due_date", dt.date(2026, 12, 8), "eft.due_date.past"),
    ],
)
def test_payment_checks(field: str, value: Any, code: str) -> None:
    found = check_payment(replace(deposit(3, "10.00", "Dana Lee"), **{field: value}), 2, CREATED)
    assert [(p.field, p.code, p.index) for p in found] == [(field, code, 2)]


def test_amount_over_ten_digits_names_the_payee() -> None:
    found = check_payment(deposit(1, "123456789.00", "Maya Chen"), 0)
    assert found[0].payee == "Maya Chen"
    assert found[0].text() == (
        "Maya Chen: 123,456,789.00 can't be paid by EFT — an EFT payment is between 0.01 and "
        "99,999,999.99."
    )
    assert found[0].as_dict()["index"] == 0


def test_every_problem_is_reported_and_nothing_is_built() -> None:
    bad = [
        deposit(1, "1.00", "Maya Chen"),
        replace(deposit(2, "1.00", "Omar Haddad"), account="12AB"),
        replace(deposit(3, "0.00", "Dana Lee"), transit="9"),
    ]
    with pytest.raises(InvalidInput) as caught:
        cpa005.build_file(replace(SETTINGS, data_centre="31"), 1, CREATED, bad)
    found = caught.value.problems
    assert [(p.index, p.code) for p in found] == [
        (None, "eft.originator.data_centre"),
        (1, "eft.payment.account"),
        (2, "eft.amount.range"),
        (2, "eft.payment.transit"),
    ]
    assert caught.value.code == "eft.originator.data_centre"
