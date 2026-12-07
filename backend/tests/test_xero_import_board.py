"""T-01-T52 — the practice's migrations board: client organisations in migration with stage,
difference and readiness %; counts per stage drill to the batches; a practice member sees only
the organisations the practice serves for them, never another practice's."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.tenancy.context import org_context
from numo9.xero_import.dryrun import run_dry_run
from numo9.xero_import.importer import run_import
from numo9.xero_import.models import ImportBatch
from numo9.xero_import.tieout import tieout
from tests.workspace_helpers import client_org, member, practice, user
from tests.xero_dataset import sample
from tests.xero_import_helpers import OWNERS, decided_batch, prepare_org

pytestmark = pytest.mark.django_db


def get(person: Any, **params: str) -> Any:
    client = Client()
    client.force_login(person)
    return client.get("/api/v1/practice/imports/xero/board", params)


def test_board_stage_difference_readiness_and_isolation() -> None:
    admin = user("admin@northstar.ca")
    firm = practice("North Star CPA", admin)
    accountant = member(firm, user("sam@northstar.ca"))
    profitex = client_org(firm, "Profitex Accounting", staff=[accountant])
    pilot = client_org(firm, "Pilot Client Inc.", staff=[accountant])
    client_org(firm, "Not Migrating Ltd", staff=[accountant])
    stranger = client_org(practice("Other CPA"), "Other Firm Client")
    for org in (profitex, pilot, stranger):
        prepare_org(org)
    done: ImportBatch = decided_batch(profitex, sample().files())
    with org_context(profitex):
        run_dry_run(done, user=OWNERS[profitex.pk])
        done.refresh_from_db()
        run_import(done, user=OWNERS[profitex.pk])
        tieout(done)
    decided_batch(pilot, sample().files(month_end_tbs=False))
    decided_batch(stranger, sample().files(month_end_tbs=False))
    board = get(admin, practice=str(firm.public_id)).json()
    rows = {r["organisation"]["name"]: r for r in board["results"]}
    assert set(rows) == {"Profitex Accounting", "Pilot Client Inc."}  # not the other firm's
    assert rows["Profitex Accounting"]["stage"] == "imported"
    assert rows["Profitex Accounting"]["difference"] == "0.00"
    assert rows["Profitex Accounting"]["readiness"] == 83  # 5 of 6: not finalised yet
    assert (
        rows["Pilot Client Inc."]["stage"] == "draft"
        and rows["Pilot Client Inc."]["readiness"] < 50
    )
    assert board["counts"]["all"] == 2 and board["counts"]["imported"] == 1
    drilled = get(admin, practice=str(firm.public_id), stage="imported").json()["results"]
    assert [r["batch"] for r in drilled] == [str(done.public_id)]
    assert drilled[0]["link"].endswith("/settings/data/move-to-numo9")
    # An accountant sees their assigned organisations; a non-member gets 404.
    mine = get(accountant.user, practice=str(firm.public_id)).json()
    assert mine["scope"] == "mine" and len(mine["results"]) == 2
    assert get(user("nobody@x.ca"), practice=str(firm.public_id)).status_code == 404
    assert get(admin, practice=str(firm.public_id), stage="nonsense").status_code == 400
