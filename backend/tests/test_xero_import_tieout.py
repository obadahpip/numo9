"""T-01-T45 — tie-out engine: Xero TB vs Numo9 TB by account at the conversion date and every
month-end; AR / AP aging vs control per contact; difference ranking — the sample dataset ties
out to 0.00; a seeded 0.01 pinpoints its account and month."""

from __future__ import annotations

from decimal import Decimal

import pytest

from numo9.tenancy.context import org_context
from numo9.xero_import.dryrun import run_dry_run
from numo9.xero_import.importer import run_import
from numo9.xero_import.models import ImportBatch, ImportRow
from numo9.xero_import.tieout import tieout
from tests.xero_dataset import sample
from tests.xero_import_helpers import OWNERS, decided_batch, import_org

pytestmark = pytest.mark.django_db


def imported(name: str) -> ImportBatch:
    org = import_org(name)
    batch: ImportBatch = decided_batch(org, sample().files())
    with org_context(org):
        assert run_dry_run(batch, user=OWNERS[org.pk])["can_import"]
        batch.refresh_from_db()
        run_import(batch, user=OWNERS[org.pk])
    return batch


def test_sample_ties_out_to_zero_at_every_date() -> None:
    batch = imported("Tie Out Ltd")
    with org_context(batch.organisation):
        result = tieout(batch)
    assert [d["date"] for d in result["dates"]] == ["2026-06-30", "2026-07-31", "2026-08-31"]
    assert result["dates"][0]["kind"] == "conversion"
    for date in result["dates"]:
        bad = [r for r in date["rows"] if Decimal(r["difference"])]
        assert date["difference"] == "0.00", (
            date["date"],
            [(r["xero_code"], r["xero"], r["numo9"]) for r in bad],
        )
    assert result["subledgers"] and all(r["difference"] == "0.00" for r in result["subledgers"])
    assert result["difference"] == "0.00" and result["ranking"] == []
    sales_tax = next(r for r in result["dates"][1]["rows"] if r["xero_code"] == "820")
    assert len(sales_tax["numo9_codes"]) >= 2  # 820 = GST/HST payable + ITC receivable…
    batch.refresh_from_db()
    assert batch.stats["tieout"]["difference"] == "0.00"


def test_seeded_cent_pinpoints_account_and_month() -> None:
    batch = imported("Off By A Cent Ltd")
    with org_context(batch.organisation):
        for row in ImportRow.objects.filter(batch=batch, file__name="tb_2026-07-31.csv"):
            if row.parsed.get("account_code") == "6200":
                debit = Decimal(row.parsed["debit"]) + Decimal("0.01")
                row.parsed = {**row.parsed, "debit": format(debit, "f")}
                row.save(update_fields=["parsed"])
        result = tieout(batch)
    first = result["ranking"][0]
    assert (first["kind"], first["key"], first["first_date"]) == ("account", "6200", "2026-07-31")
    assert first["difference"] == "-0.01"
    assert result["difference"] == "0.01"


def test_api() -> None:
    from django.test import Client

    batch = imported("Tie Out Api Ltd")
    client = Client()
    client.force_login(OWNERS[batch.organisation_id])
    url = f"/api/v1/o/{batch.organisation.public_id}/imports/xero/batches/{batch.public_id}/tieout"
    assert client.get(url).status_code == 404
    ran = client.post(url)
    assert ran.status_code == 200 and ran.json()["difference"] == "0.00"
    assert client.get(url).json()["dates"] == ran.json()["dates"]


def test_drill_down_and_explain_this_difference() -> None:
    from django.test import Client

    batch = imported("Drill Down Ltd")
    with org_context(batch.organisation):
        for row in ImportRow.objects.filter(batch=batch, file__name="tb_2026-07-31.csv"):
            if row.parsed.get("account_code") == "6200":
                row.parsed = {**row.parsed, "debit": "84.01"}
                row.save(update_fields=["parsed"])
        tieout(batch)
    client = Client()
    client.force_login(OWNERS[batch.organisation_id])
    url = f"/api/v1/o/{batch.organisation.public_id}/imports/xero/batches/{batch.public_id}/tieout"
    shown = client.get(f"{url}/drill", {"code": "6200", "date": "2026-07-31"}).json()
    assert shown["xero_rows"][0]["debit"] == "84.01" and shown["xero_rows"][0]["file"]
    assert [ln["debit"] for ln in shown["numo9_lines"]] == ["84.00"]  # the July spend
    assert "0.01" in shown["explanation"] and "2026-07-31" in shown["explanation"]
    assert client.get(f"{url}/drill", {"code": "6200"}).status_code == 400
    opening = client.get(f"{url}/drill", {"code": "1010", "date": "2026-06-30"}).json()
    assert opening["numo9_lines"][0]["debit"] == "25000.00"  # the C-05 opening journal
    assert "ties out" in opening["explanation"]
