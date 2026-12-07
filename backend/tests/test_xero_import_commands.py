"""T-01-T51 — operator commands (CI smoke): import_xero --org --dir --dry-run, then for real;
tieout <org> <date>; undo_import_batch <id>."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from numo9.tenancy.context import org_context
from numo9.xero_import.models import ImportBatch
from tests.xero_dataset import sample
from tests.xero_import_helpers import OWNERS, import_org

pytestmark = pytest.mark.django_db


def run(*args: Any) -> str:
    out = io.StringIO()
    call_command(*args, stdout=out)
    return out.getvalue()


def test_import_tieout_and_undo_commands(s3: str, clamd: Any, tmp_path: Path) -> None:
    for _folder, name, data in sample().files():
        (tmp_path / name).write_bytes(data)
    org = import_org("Operator Run Ltd")
    email = OWNERS[org.pk].email
    common = ("--org", str(org.public_id), "--dir", str(tmp_path), "--user", email)
    dry = json.loads(
        run(
            "import_xero",
            *common,
            "--conversion-date",
            "2026-07-01",
            "--dry-run",
            "--accept-suggestions",
        )
    )
    assert dry["imported"] is False and dry["dry_run"]["can_import"] is True
    assert {f["type"] for f in dry["files"]} >= {
        "chart_of_accounts",
        "sales_invoices",
        "trial_balance",
    }
    with org_context(org):
        batch = ImportBatch.objects.get()
        assert batch.status == "dry_run"
    # Again for real: the same batch; files already uploaded are refused as duplicates, so a
    # clean folder run is a new batch — undo the dry-run batch first.
    run("undo_import_batch", str(batch.public_id), "--reason", "Rehearsal", "--user", email)
    done = json.loads(
        run("import_xero", *common, "--conversion-date", "2026-07-01", "--accept-suggestions")
    )
    assert done["imported"] is True and done["difference"] == "0.00"
    assert "difference 0.00" in run("tieout", str(org.public_id), "2026-07-31")
    assert "difference 0.00" in run("tieout", org.name, "2026-06-30")
    with pytest.raises(CommandError, match="No trial balance"):
        run("tieout", org.name, "2026-07-15")
    undone = json.loads(run("undo_import_batch", done["batch"], "--reason", "Smoke test"))
    assert undone["reason"] == "Smoke test"
    with pytest.raises(CommandError, match="No import batch"):
        run("undo_import_batch", "00000000-0000-4000-8000-000000000000")
