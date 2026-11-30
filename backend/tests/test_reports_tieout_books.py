"""K-07-T20 — ``manage.py tieout_books``: passes on the ledger fixtures, fails (exit 1, naming the
organisation and the figures) on injected drift — in the totals or in an account's columns."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from numo9.ledger import year_end_fixture

pytestmark = pytest.mark.django_db


def run(*args: str) -> tuple[str, str]:
    out, err = StringIO(), StringIO()
    call_command("tieout_books", *args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def test_fixtures_reconcile() -> None:
    out, err = run("--load")
    assert "both books reconcile" in out and err == ""
    assert "2 organisation(s)" in out


def test_injected_drift_fails_the_gate() -> None:
    year_end_fixture.load()
    err = StringIO()
    with pytest.raises(CommandError, match="drift"):
        call_command("tieout_books", "--inject-drift", stdout=StringIO(), stderr=err)
    assert "Northwind" in err.getvalue() and "(difference 0.01)" in err.getvalue()


def test_an_account_that_drifted_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    from numo9.reports import book_reconciliation as module

    organisation = year_end_fixture.load()
    original = module.AccountRow.difference

    def drifted(self: Any) -> Any:
        found = original.fget(self)  # type: ignore[attr-defined]
        return found + 1 if self.account.code == "1000" or self.accounting_only else found

    monkeypatch.setattr(module.AccountRow, "difference", property(drifted))
    err = StringIO()
    with pytest.raises(CommandError):
        call_command(
            "tieout_books",
            "--org",
            str(organisation.public_id),
            stdout=StringIO(),
            stderr=err,
        )
    assert "differs by 1.00" in err.getvalue()
