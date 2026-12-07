"""T-05-T22 — parallel-run reconciliation report: GST/HST lines 101–115 and the payroll register
(gross, CPP, CPP2, EI, tax, net per employee) compared with the legacy figures uploaded as CSV;
every difference shown and explained; reconciled only when all are 0.00 or explained."""

from __future__ import annotations

from decimal import Decimal
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command

from numo9.golive import parallel_run as pr
from numo9.payroll.run_models import PayRun
from numo9.tax.models import FilingPeriod, PeriodStatus
from numo9.tenancy.context import org_context
from numo9.training.organisation import build_training_organisation
from tests.test_platform_lists import staff

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    org = build_training_organisation(trainer_email="trainer@example.test").organisation
    with org_context(org):
        q2 = FilingPeriod.objects.filter(status=PeriodStatus.FILED).order_by("start")[1]
        run = PayRun.objects.get()
    return {"org": org, "q2": q2, "run": run}


def gst_csv(lines: dict[str, Decimal], **changes: str) -> bytes:
    rows = {k: f"{v:.2f}" for k, v in lines.items()} | changes
    body = "﻿Line;Amount\n" + "".join(f"{k};{v}\n" for k, v in rows.items())
    return body.encode("utf-8")


def register_csv(
    register: dict[str, dict[str, Any]], tweak: dict[str, dict[str, str]] | None = None
) -> str:
    out = "employee,gross,cpp,cpp2,ei,income_tax,net\n"
    for name, e in register.items():
        values = {c: f"{e[c]:.2f}" for c in pr.PAYROLL_COLUMNS} | (tweak or {}).get(name, {})
        out += ",".join([name, *(values[c] for c in pr.PAYROLL_COLUMNS)]) + "\n"
    return out


def test_gst_lines_match_then_a_difference_must_be_explained(books: dict[str, Any]) -> None:
    ours = pr.numo9_gst_lines(books["q2"])
    assert ours["103"] == Decimal("390.00") and ours["106"] == Decimal("130.00")  # 3,000 × 13 %
    same = pr.gst_report(books["q2"], gst_csv(ours))
    assert same.reconciled and {r.status for r in same.rows} == {"match"}
    assert [r.key for r in same.rows] == [k for k in pr.GST_LINES if k in ours]
    off = pr.gst_report(books["q2"], gst_csv(ours, **{"103": "390.01"}))
    row = next(r for r in off.rows if r.key == "103")
    assert (row.difference, row.status, off.reconciled) == (Decimal("-0.01"), "difference", False)
    explained = pr.gst_report(
        books["q2"], gst_csv(ours, **{"103": "390.01"}), {"103": "Legacy rounds per line"}
    )
    assert explained.reconciled and explained.as_dict()["explained"] == 1


def test_payroll_register_per_employee_and_columns(books: dict[str, Any]) -> None:
    register = pr.numo9_register(books["run"])
    assert set(register) == {"Maya Chen", "Omar Haddad"}
    maya = register["Maya Chen"]
    assert (maya["cpp"], maya["ei"], maya["income_tax"]) == (
        Decimal("143.27"),
        Decimal("42.63"),
        Decimal("382.10"),
    )
    assert (
        maya["gross"] > 0
        and maya["net"] == maya["gross"] - maya["cpp"] - maya["ei"] - maya["income_tax"]
    )
    ok = pr.payroll_report(books["run"], register_csv(register))
    assert ok.reconciled and len(ok.rows) == 12 and not ok.unmatched
    tweaked = register_csv(register, {"Omar Haddad": {"ei": "42.64"}})
    report = pr.payroll_report(books["run"], tweaked + "Ghost Worker,100.00,,,,,100.00\n")
    statuses = {r.key: r.status for r in report.rows}
    assert statuses["Omar Haddad:ei"] == "difference"
    assert statuses["Ghost Worker:gross"] == "difference" and report.unmatched == ["Ghost Worker"]
    assert not report.reconciled
    assert "Omar Haddad:ei,Omar Haddad — ei,42.63,42.64,-0.01,difference," in report.to_csv()


def test_legacy_file_errors_name_the_row_and_column(books: dict[str, Any]) -> None:
    with pytest.raises(pr.LegacyFileError, match="Missing column"):
        pr.gst_report(books["q2"], b"line,value\n101,1\n")
    with pytest.raises(pr.LegacyFileError, match="Row 2, column line"):
        pr.gst_report(books["q2"], b"line,amount\n999,1\n")
    with pytest.raises(pr.LegacyFileError, match="Row 3, column amount"):
        pr.gst_report(books["q2"], b"line,amount\n101,1\n103,abc\n")
    assert pr.amount("(1,234.56)", "x") == Decimal("-1234.56")
    assert pr.amount("$ 12", "x") == Decimal("12.00") and pr.amount("", "x") == Decimal("0.00")


def test_command_and_api(books: dict[str, Any], tmp_path: Path) -> None:
    ours = pr.numo9_gst_lines(books["q2"])
    legacy = tmp_path / "gst.csv"
    legacy.write_bytes(gst_csv(ours, **{"103": "390.01"}))
    out = StringIO()
    with pytest.raises(CommandError, match="Unexplained"):
        call_command(
            "parallel_run_report",
            "gst",
            "--period",
            str(books["q2"].public_id),
            "--legacy",
            str(legacy),
            stdout=out,
        )
    report_file = tmp_path / "report.csv"
    call_command(
        "parallel_run_report",
        "gst",
        "--period",
        str(books["q2"].public_id),
        "--legacy",
        str(legacy),
        "--explain",
        "103=Legacy rounds per line",
        "--out",
        str(report_file),
        stdout=out,
    )
    assert "RECONCILED" in out.getvalue() and "reconciled,yes" in report_file.read_text()

    owner = staff("platform_owner")
    support = staff("platform_support")
    upload = {
        "period": str(books["q2"].public_id),
        "legacy": SimpleUploadedFile("gst.csv", gst_csv(ours), "text/csv"),
    }
    answer = owner.post("/api/v1/platform/parallel-run/gst", upload)
    assert answer.status_code == 200 and answer.json()["reconciled"] is True
    register = pr.numo9_register(books["run"])
    csv_answer = owner.post(
        "/api/v1/platform/parallel-run/payroll",
        {
            "run": str(books["run"].public_id),
            "legacy": SimpleUploadedFile("p.csv", register_csv(register).encode(), "text/csv"),
            "format": "csv",
        },
    )
    assert csv_answer.status_code == 200 and csv_answer["Content-Type"].startswith("text/csv")
    bad = owner.post(
        "/api/v1/platform/parallel-run/gst",
        {
            "period": str(books["q2"].public_id),
            "legacy": SimpleUploadedFile("x.csv", b"a,b\n1,2\n"),
        },
    )
    assert bad.status_code == 400 and "Missing column" in str(bad.json())
    refused = support.post(
        "/api/v1/platform/parallel-run/gst",
        {
            "period": str(books["q2"].public_id),
            "legacy": SimpleUploadedFile("g.csv", gst_csv(ours)),
        },
    )
    assert refused.status_code == 403
