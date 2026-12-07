"""S-05-T04 — the backup verification queries (infra/backup/verify/verify.sql) run against the
real schema with a posted ledger: every check returns a value, the books balance, and the
checksum of the old range equals the full checksum when nothing was added. (The restore of a real
backup into a scratch instance needs the production repository.)"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from django.db import connection

from numo9.ledger import year_end_fixture

pytestmark = pytest.mark.django_db
SQL = Path(__file__).resolve().parents[2] / "infra" / "backup" / "verify" / "verify.sql"


def run(prev_max_id: int) -> dict[str, str]:
    text = SQL.read_text(encoding="utf-8")
    text = "\n".join(line for line in text.splitlines() if not line.startswith(("--", "\\")))
    results: dict[str, str] = {}
    with connection.cursor() as cursor:
        for statement in (s.strip() for s in text.split(";")):
            if not statement:
                continue
            cursor.execute(statement.replace(":prev_max_id", str(int(prev_max_id))))
            key, value = cursor.fetchone()
            results[key] = str(value)
    return results


def test_checks_on_a_posted_ledger() -> None:
    year_end_fixture.load()

    first = run(prev_max_id=0)

    assert int(first["rows.tenancy_organisation"]) >= 1
    assert int(first["rows.ledger_journalline"]) > 0
    assert first["unbalanced_entries"] == "0"
    assert first["unbalanced_orgs"] == "0"
    assert int(first["max_line_id"]) > 0
    assert first["checksum.upto_prev"] == "0"  # nothing before line 0
    assert re.fullmatch(r"\d+", first["checksum.all"]) and first["checksum.all"] != "0"

    again = run(prev_max_id=int(first["max_line_id"]))
    assert again["checksum.upto_prev"] == first["checksum.all"]  # nothing changed

    partial = run(prev_max_id=int(first["max_line_id"]) - 1)
    assert partial["checksum.upto_prev"] != first["checksum.all"]  # the range matters


def test_every_query_yields_one_key() -> None:
    keys = run(prev_max_id=0).keys()
    assert {
        "unbalanced_entries",
        "unbalanced_orgs",
        "max_line_id",
        "checksum.upto_prev",
        "checksum.all",
    } <= keys
    assert sum(k.startswith("rows.") for k in keys) == 8
