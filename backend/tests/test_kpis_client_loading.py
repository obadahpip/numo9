"""H-13-T11 — loading the client's KPI formulas as approved versions (``load_client_kpis``).

The client material has not been received, so the procedure is proven on a stand-in file with
``material.status: received``: drafts by the author, approved by another person, resolved instead
of the Numo9 default (the KPI loses its default badge); everything refused while the status is
``not_yet_received``; a formula input without a catalogue source refused (never free SQL); a
registry refusal (self-approval, invalid expression) loads nothing; the dry run saves nothing. The
real file (tests/fixtures/analytics/client_kpis.yaml) stays "not yet received" — its client cases
are xfail (strict) until then (H-13-T12)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from django.core.management import CommandError, call_command

from numo9.accounts.models import User
from numo9.formulas.models import Formula
from numo9.formulas.services import resolve
from numo9.kpis.client_formulas import MaterialInvalid, read_material
from numo9.kpis.evaluation import evaluate_period
from tests.kpi_helpers import OCT, kpi_books

pytestmark = pytest.mark.django_db


def material(tmp_path: Path, status: str = "received", **extra: Any) -> Path:
    data = {
        "material": {"status": status, "received_on": "2027-01-15", "reference": "Manual v3"},
        "formulas": [
            {
                "kpi": "kpi.inventory.gross_margin_pct",
                "expression": "(R - C) / C * 100",
                "source": "Manual v3, p. 12, §4.1",
            },
            {
                "kpi": "kpi.inventory.dio",
                "expression": "AI / C * 365",
                "source": "Manual v3, p. 14, §4.3 (on a 365-day year)",
            },
        ],
        "cases": [],
        **extra,
    }
    path = tmp_path / "client_kpis.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def people() -> tuple[User, User]:
    return (
        User.objects.create_user("ana@northstar-tests.ca", name="Ana Roy"),
        User.objects.create_user("lee@northstar-tests.ca", name="Lee Chan"),
    )


def test_loaded_and_approved_client_formulas_win(tmp_path: Path, people: Any) -> None:
    books = kpi_books()
    call_command(
        "load_client_kpis", str(material(tmp_path)), author="ana@northstar-tests.ca",
        approver="lee@northstar-tests.ca",
    )  # fmt: skip
    margin = resolve("kpi.inventory.gross_margin_pct")
    assert margin is not None
    assert (margin.version, margin.status, margin.is_default) == (2, "approved", False)
    assert margin.source_note == "Client formula — Manual v3, p. 12, §4.1"
    assert (margin.created_by, margin.approved_by) == people
    assert [i["name"] for i in margin.inputs] == ["C", "R"]  # the default's rows for its inputs
    kpis = evaluate_period(books["org"], "inventory", *OCT)["kpis"]
    gross = kpis["kpi.inventory.gross_margin_pct"]
    assert (gross["value"], gross["formula"]["is_default"]) == ("1076.5", False)  # 915 / 85
    dio = kpis["kpi.inventory.dio"]
    assert dio["value"] == "179.4"  # 1,295 / 31 / 85 × 365


def test_drafts_wait_without_an_approver(tmp_path: Path, people: Any) -> None:
    call_command("load_client_kpis", str(material(tmp_path)), author="ana@northstar-tests.ca")
    drafts = Formula.objects.filter(key__startswith="kpi.", status="draft")
    assert drafts.count() == 2
    assert resolve("kpi.inventory.gross_margin_pct").is_default  # type: ignore[union-attr]


def test_refused_until_the_material_is_received(tmp_path: Path, people: Any) -> None:
    with pytest.raises(CommandError, match="not yet received"):
        call_command(
            "load_client_kpis", str(material(tmp_path, "not_yet_received")),
            author="ana@northstar-tests.ca", approver="lee@northstar-tests.ca",
        )  # fmt: skip
    assert not Formula.objects.filter(key__startswith="kpi.", version__gt=1).exists()


def test_refusals_load_nothing(tmp_path: Path, people: Any) -> None:
    with pytest.raises(CommandError, match="another person must approve"):
        call_command(
            "load_client_kpis", str(material(tmp_path)), author="ana@northstar-tests.ca",
            approver="ana@northstar-tests.ca",
        )  # fmt: skip
    path = material(tmp_path)
    data = yaml.safe_load(path.read_text())
    data["formulas"].append(
        {"kpi": "kpi.inventory.gmroi", "expression": "(R - C) / AI / W", "source": "p. 15"}
    )
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(MaterialInvalid, match="W have no data source"):
        read_material(path)
    call_command(
        "load_client_kpis", str(material(tmp_path)), author="ana@northstar-tests.ca",
        approver="lee@northstar-tests.ca", dry_run=True,
    )  # fmt: skip
    assert not Formula.objects.filter(key__startswith="kpi.", version__gt=1).exists()
