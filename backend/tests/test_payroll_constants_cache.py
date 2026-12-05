"""N-01-T05 — cache invalidation on activation: a new edition is visible immediately.

Integration: constants_for is answered from the caches (resolver + built constants); activating a
July edition, or a corrected edition for the same date, changes the answer on the very next call
— no manual cache clearing. The built-constants cache is also dropped once the activation commits.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache

from numo9.payroll.activation import activate_edition
from numo9.payroll.constants import _constants_of, clear_cache, constants_for
from numo9.payroll.editions import upload_edition
from numo9.payroll.models import PayrollEdition
from tests.payroll_helpers import payload_bytes, sample_payload

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture(autouse=True)
def _fresh() -> None:
    cache.clear()
    clear_cache()


def uploaded(payload: dict[str, Any]) -> PayrollEdition:
    edition = upload_edition(payload_bytes(payload), "e.json").edition
    assert edition is not None
    return edition


def with_cea(value: str, effective_from: str = "2026-07-01") -> dict[str, Any]:
    payload = sample_payload(effective_from=effective_from)
    next(r for r in payload["misc"] if r["code"] == "cea")["value"] = value
    payload["metadata"]["edition_name"] = f"Edition {effective_from} cea {value}"
    return payload


def test_new_edition_visible_immediately() -> None:
    activate_edition(uploaded(sample_payload()))
    assert constants_for(D(2026, 7, 17), "ON").canada_employment_amount == Decimal("1501")
    july = uploaded(with_cea("1600"))
    assert constants_for(D(2026, 7, 17), "ON").canada_employment_amount == Decimal("1501")
    activate_edition(july)
    constants = constants_for(D(2026, 7, 17), "ON")
    assert constants.canada_employment_amount == Decimal("1600")
    assert constants.edition_id == july.pk
    # pay dates before July keep January
    assert constants_for(D(2026, 6, 30), "ON").canada_employment_amount == Decimal("1501")


def test_corrected_edition_for_the_same_date_replaces_cached_constants() -> None:
    activate_edition(uploaded(sample_payload()))
    assert constants_for(D(2026, 3, 1), "ON").canada_employment_amount == Decimal("1501")
    corrected = uploaded(with_cea("1555", effective_from="2026-01-01"))
    activate_edition(corrected)
    assert constants_for(D(2026, 3, 1), "ON").edition_id == corrected.pk
    assert constants_for(D(2026, 3, 1), "ON").canada_employment_amount == Decimal("1555")


def test_built_constants_dropped_after_the_activation_commits(
    django_capture_on_commit_callbacks: Any,
) -> None:
    activate_edition(uploaded(sample_payload()))
    constants_for(D(2026, 3, 1), "ON")
    assert _constants_of.cache_info().currsize == 1
    july = uploaded(with_cea("1600"))
    with django_capture_on_commit_callbacks(execute=True):
        activate_edition(july)
    assert _constants_of.cache_info().currsize == 0
