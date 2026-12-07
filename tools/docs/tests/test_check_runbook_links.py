"""Tests for the alert → runbook link check (T-04-T12)."""

from __future__ import annotations

from pathlib import Path

from check_runbook_links import ROOT, find_problems, main, resolve, slugify

RULES = """groups:
- name: g
  rules:
  - alert: Good
    expr: up == 0
    labels: {runbook_url: "https://github.com/o/r/blob/main/docs/rb.md#rb-01"}
  - alert: SitePage
    expr: up == 0
    annotations: {runbook_url: "https://docs.example.test/rb/#first-steps"}
  - alert: Missing
    expr: up == 0
  - alert: BadAnchor
    expr: up == 0
    annotations: {runbook_url: "rb.md#rb-99"}
  - alert: BadPage
    expr: up == 0
    annotations: {runbook_url: "nope.md#x"}
  - record: not_an_alert
    expr: sum(up)
"""


def docs(tmp_path: Path) -> Path:
    root = tmp_path / "docs"
    root.mkdir()
    (root / "rb.md").write_text(
        "# Alerts\n\n## RB-01 — API down { #rb-01 }\n\n## First steps\n", encoding="utf-8"
    )
    return root


def test_slugify_matches_mkdocs() -> None:
    assert slugify("First steps per alert class") == "first-steps-per-alert-class"
    assert slugify("`ledger_account` — Account") == "ledger_account-account"
    assert slugify("Café: déjà vu") == "cafe-deja-vu"


def test_resolve_accepts_repo_site_and_relative_forms(tmp_path: Path) -> None:
    root = docs(tmp_path)
    assert resolve("https://github.com/o/r/blob/main/docs/rb.md#rb-01", root) == (
        root / "rb.md",
        "rb-01",
    )
    assert resolve("https://docs.example.test/rb/#x", root) == (root / "rb.md", "x")
    assert resolve("rb.md", root) == (root / "rb.md", "")
    assert resolve("missing/", root)[0] is None


def test_every_rule_needs_an_existing_page_and_anchor(tmp_path: Path) -> None:
    root = docs(tmp_path)
    rules = tmp_path / "rules.yml"
    rules.write_text(RULES, encoding="utf-8")
    (tmp_path / "template.yml").write_text("a: {{ .Broken }\n", encoding="utf-8")
    count, problems = find_problems([tmp_path], root)
    assert count == 5
    assert sorted((p.alert, p.message.split(" ")[0]) for p in problems) == [
        ("BadAnchor", "anchor"),
        ("BadPage", "runbook"),
        ("Missing", "no"),
    ]


def test_repository_passes() -> None:
    assert main([str(ROOT / "infra")]) == 0


def test_runbook_alert_classes_page_exists() -> None:
    page = ROOT / "docs" / "runbook" / "alert-response.md"
    assert "{ #classes }" in page.read_text(encoding="utf-8")
