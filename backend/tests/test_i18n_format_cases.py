"""Shared format fixture (X-01-T07, ADR-0021): numo9.i18n.fmt produces every ``expected`` of
packages/i18n-format/i18n_format_cases.json — the file @numo9/i18n-format's Vitest suite runs."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.i18n.format_cases import load_cases, run_case

CASES = load_cases()


@pytest.mark.parametrize(
    "case", CASES, ids=[f"{c['fn']}-{c['value']}-{c['locale']}" for c in CASES]
)
def test_backend_matches_the_shared_case(case: dict[str, Any]) -> None:
    assert run_case(case) == case["expected"]


def test_fixture_covers_every_function_in_both_locales() -> None:
    seen = {(c["fn"], c["locale"]) for c in CASES}
    functions = ("money", "decimal", "percent", "date", "time", "dateTime")
    assert {(fn, locale) for fn in functions for locale in ("en-CA", "fr-CA")} <= seen


def test_unknown_function_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown fn"):
        run_case({"fn": "ordinal", "value": "1", "locale": "en-CA"})
