"""N-12-T09 — ``edition_for(jurisdiction, pay_date)`` (cached).

Acceptance: pay date 17 Jul 2026 → the July edition. Also: 30 Jun → January; nothing in force →
payroll.edition.none; unknown jurisdiction refused; answers are cached and a new activation is
visible on the next call.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from numo9.payroll.activation import activate_edition
from numo9.payroll.models import EditionStatus, PayrollEdition, PayrollError
from numo9.payroll.resolver import edition_for, edition_id_for
from tests.payroll_helpers import make_edition

pytestmark = pytest.mark.django_db

D = dt.date


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


def active(day: dt.date) -> PayrollEdition:
    edition = make_edition(name=f"T4127 {day:%B} 2026", effective_from=day)
    edition.transition(EditionStatus.VALIDATED)
    edition.save()
    return activate_edition(edition)


def test_pay_date_selects_the_edition_in_force() -> None:
    january = active(D(2026, 1, 1))
    july = active(D(2026, 7, 1))
    assert edition_for("ON", D(2026, 7, 17)) == july
    assert edition_for("ON", D(2026, 6, 30)) == january
    assert edition_for("QC", D(2026, 7, 1)) == july
    assert edition_for("FED", D(2026, 1, 1)) == january


def test_no_edition_in_force() -> None:
    active(D(2026, 1, 1))
    with pytest.raises(PayrollError) as caught:
        edition_for("ON", D(2025, 12, 31))
    assert caught.value.error_dict["pay_date"][0].code == "payroll.edition.none"


def test_drafts_and_validated_editions_are_never_resolved() -> None:
    make_edition()
    with pytest.raises(PayrollError):
        edition_for("ON", D(2026, 3, 1))


def test_unknown_jurisdiction() -> None:
    with pytest.raises(PayrollError) as caught:
        edition_for("XX", D(2026, 3, 1))
    assert caught.value.error_dict["jurisdiction"][0].code == "payroll.edition.jurisdiction"


def test_answers_are_cached() -> None:
    active(D(2026, 1, 1))
    edition_id_for("ON", D(2026, 3, 1))
    with CaptureQueriesContext(connection) as queries:
        edition_id_for("ON", D(2026, 3, 1))
    assert len(queries) == 0


def test_a_new_activation_is_visible_on_the_next_call() -> None:
    january = active(D(2026, 1, 1))
    assert edition_for("ON", D(2026, 7, 17)) == january  # cached answer
    july = active(D(2026, 7, 1))
    assert edition_for("ON", D(2026, 7, 17)) == july
