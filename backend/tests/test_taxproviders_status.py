"""P-06-T03 — normalised status enum + the provider mapping table. Acceptance: an unknown status
maps to needs_review."""

from __future__ import annotations

import pytest

from numo9.taxproviders.interface import FINAL, PaymentStatus, ProviderStatus, normalise
from numo9.taxproviders.status import mapping_table


@pytest.mark.parametrize(
    ("provider", "raw", "expected"),
    [
        ("stub", "created", "initiated"),
        ("stub", "PENDING", "submitted"),
        ("stub", " sent to cra ", "submitted"),
        ("stub", "accepted", "confirmed"),
        ("stub", "rejected", "failed"),
        ("stub", "voided", "cancelled"),
        ("stub", "canceled", "cancelled"),  # _common words work for every provider
        ("bank_file", "downloaded", "submitted"),
        ("bank_file", "bank-processed", "confirmed"),
        ("production", "confirmed", "confirmed"),
        ("unregistered", "failed", "failed"),
    ],
)
def test_known_statuses_map(provider: str, raw: str, expected: str) -> None:
    assert normalise(provider, raw) == expected


@pytest.mark.parametrize(
    ("provider", "raw"),
    [
        ("stub", "on_hold_by_agency"),
        ("stub", ""),
        ("bank_file", "accepted"),  # a stub word means nothing for the bank file
        ("production", "SETTLED_T2"),
        ("unregistered", "weird"),
    ],
)
def test_unknown_maps_to_needs_review(provider: str, raw: str) -> None:
    assert normalise(provider, raw) is PaymentStatus.NEEDS_REVIEW


def test_table_and_finals() -> None:
    table = mapping_table()
    assert set(table) >= {"_common", "stub", "stub_http", "bank_file", "production"}
    assert all(isinstance(v, PaymentStatus) for words in table.values() for v in words.values())
    assert {"confirmed", "failed", "cancelled"} == FINAL
    assert ProviderStatus("r", "confirmed", "accepted").final
    assert not ProviderStatus("r", "needs_review", "x").final
    assert [s.value for s in PaymentStatus] == [
        "initiated",
        "submitted",
        "confirmed",
        "failed",
        "cancelled",
        "needs_review",
    ]
