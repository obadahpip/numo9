"""N-12-T07 — diff of an edition against the edition in force before it.

Acceptance: the diff lists changed values only. Also: added / removed rows, brackets matched by
position, the previous edition picked by date, no previous → everything added.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.payroll.diff import ADDED, CHANGED, REMOVED, diff_editions, previous_edition
from numo9.payroll.editions import upload_edition
from numo9.payroll.models import EditionStatus, PayrollEdition
from tests.payroll_helpers import payload_bytes, sample_payload

pytestmark = pytest.mark.django_db


def upload(payload: dict[str, Any], *, active: bool = False) -> PayrollEdition:
    edition = upload_edition(payload_bytes(payload), "e.json").edition
    assert edition is not None and edition.status == EditionStatus.VALIDATED
    if active:
        edition.transition(EditionStatus.ACTIVE)
        edition.save()
    return edition


def july(change: Any = None) -> dict[str, Any]:
    payload = sample_payload(effective_from="2026-07-01")
    if change:
        change(payload)
    return payload


def test_identical_figures_have_no_diff() -> None:
    upload(sample_payload(), active=True)
    assert diff_editions(upload(july())) == []


def test_only_changed_values_are_listed() -> None:
    upload(sample_payload(), active=True)

    def change(p: dict[str, Any]) -> None:
        next(r for r in p["misc"] if r["code"] == "cea")["value"] = "1600"
        on = next(r for r in p["provincial_constants"] if r["jurisdiction"] == "ON")
        on["value"] = "12989"
        on["note"] = "notes are not figures"

    entries = diff_editions(upload(july(change)))
    assert [(e.section, e.key, e.field, e.old, e.new, e.change) for e in entries] == [
        ("provincial_constants", "ON bpa", "value", "12000", "12989", CHANGED),
        ("misc", "cea", "value", "1501", "1600", CHANGED),
    ]


def test_brackets_are_matched_by_position() -> None:
    upload(sample_payload(), active=True)

    def index(p: dict[str, Any]) -> None:
        p["federal"][3]["upper"] = "260000"
        p["federal"][4]["lower"] = "260000"
        p["federal"][4]["constant"] = "26085"

    entries = diff_editions(upload(july(index)))
    assert {(e.key, e.field, e.change) for e in entries} == {
        ("bracket 4", "upper", CHANGED),
        ("bracket 5", "lower", CHANGED),
        ("bracket 5", "constant", CHANGED),
    }


def test_added_and_removed_rows() -> None:
    upload(sample_payload(), active=True)

    def change(p: dict[str, Any]) -> None:
        p["misc"].append({"code": "lcf_max", "value": "750"})
        p["claim_codes"] = p["claim_codes"][:1]

    entries = diff_editions(upload(july(change)))
    assert ("misc", "lcf_max", "value", None, "750", ADDED) in [
        (e.section, e.key, e.field, e.old, e.new, e.change) for e in entries
    ]
    removed = {(e.key, e.field) for e in entries if e.change == REMOVED}
    assert removed == {("FED code 1", "claim_from"), ("FED code 1", "tc")}


def test_previous_edition_is_the_one_in_force_on_the_effective_date() -> None:
    assert previous_edition(upload(sample_payload())) is None  # nothing active yet
    january = PayrollEdition.objects.get()
    january.transition(EditionStatus.ACTIVE)
    january.save()
    new = upload(july())
    assert previous_edition(new) == january


def test_without_a_previous_edition_everything_is_added() -> None:
    entries = diff_editions(upload(sample_payload()))
    assert entries and {e.change for e in entries} == {ADDED}
    assert ("statutory", "CPP max_contribution", "value", None, "4230.45") in [
        (e.section, e.key, e.field, e.old, e.new) for e in entries
    ]
