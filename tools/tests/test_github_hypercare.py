"""Tests for the hypercare GitHub set-up as code (T-05H-T04)."""

from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

import github_hypercare as gh  # noqa: E402


def test_repository_definitions_are_consistent() -> None:
    assert gh.check() == []


def test_main_check_exit_code() -> None:
    out = io.StringIO()
    assert gh.main(["check"], out=out) == 0
    assert "0 problem(s)" in out.getvalue()


def test_check_finds_an_undefined_label_and_a_missing_sla_field(tmp_path: Path) -> None:
    root = tmp_path / ".github"
    shutil.copytree(gh.GITHUB / "ISSUE_TEMPLATE", root / "ISSUE_TEMPLATE")
    shutil.copytree(gh.GITHUB / "projects", root / "projects")
    labels = [label for label in gh.load_labels() if label["name"] != "statutory-update"]
    (root / "labels.yml").write_text(json.dumps({"labels": labels}))  # JSON is YAML
    board = gh.load_board()
    board["fields"] = [f for f in board["fields"] if f["name"] != "Acknowledge by"]
    (root / "projects" / "hypercare.yml").write_text(json.dumps(board))
    problems = gh.check(root)
    assert "labels.yml: required label 'statutory-update' missing" in problems
    assert any("statutory-update.yml: label 'statutory-update'" in p for p in problems)
    assert "projects/hypercare.yml: SLA field 'Acknowledge by' missing" in problems


def test_every_form_has_the_expected_shape() -> None:
    forms = gh.load_forms()
    assert set(forms) >= gh.REQUIRED_FORMS
    defect = forms["hypercare-defect.yml"]
    severity = next(item for item in defect["body"] if item.get("id") == "severity")
    assert [o.split(" ")[0] for o in severity["attributes"]["options"]] == [
        "Sev-1",
        "Sev-2",
        "Sev-3",
        "Sev-4",
    ]
    adjustment = forms["warranty-adjustment.yml"]
    assert {"module", "schedule_a"} <= {item.get("id") for item in adjustment["body"]}


def test_label_plan_creates_and_updates_only_differences() -> None:
    wanted = [
        {"name": "sev-1", "color": "b60205", "description": "Critical"},
        {"name": "sev-2", "color": "d93f0b", "description": "High"},
        {"name": "sev-3", "color": "fbca04", "description": "Medium"},
    ]
    existing = [
        {"name": "Sev-1", "color": "B60205", "description": "Critical"},  # same, case aside
        {"name": "sev-2", "color": "000000", "description": "High"},
        {"name": "wontfix", "color": "ffffff", "description": ""},  # left alone
    ]
    plan = gh.label_plan(wanted, existing)
    assert plan == [("update", wanted[1]), ("create", wanted[2])]


class FakeGitHub:
    def __init__(self, labels: list[dict[str, str]], projects: list[dict[str, object]]) -> None:
        self.labels = labels
        self.projects = projects
        self.calls: list[gh.Call] = []

    def __call__(self, call: gh.Call) -> tuple[int, str]:
        self.calls.append(call)
        assert call.url.startswith("https://api.github.com/")
        assert call.headers["Authorization"] == "Bearer t0ken"
        if call.method == "GET" and "/labels" in call.url:
            return 200, json.dumps(self.labels)
        if call.url.endswith("/labels") and call.method == "POST":
            return 201, call.body.decode() if call.body else "{}"
        if call.method == "PATCH":
            return 200, "{}"
        if call.url.endswith("/graphql"):
            query = json.loads(call.body or b"{}")["query"]
            if "repositoryOwner" in query:
                return 200, json.dumps(
                    {
                        "data": {
                            "repositoryOwner": {"id": "O1", "projectsV2": {"nodes": self.projects}}
                        }
                    }
                )
            if "createProjectV2Field" in query:
                return 200, json.dumps(
                    {"data": {"createProjectV2Field": {"projectV2Field": {"id": "F"}}}}
                )
            if "createProjectV2" in query:
                return 200, json.dumps({"data": {"createProjectV2": {"projectV2": {"id": "P1"}}}})
        return 404, "{}"


def test_labels_dry_run_sends_only_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    fake = FakeGitHub(labels=[], projects=[])
    out = io.StringIO()
    assert gh.main(["labels", "--repo", "acme/numo9", "--dry-run"], transport=fake, out=out) == 0
    assert {call.method for call in fake.calls} == {"GET"}
    assert "create label sev-1" in out.getvalue()


def test_labels_apply_creates_every_label(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    fake = FakeGitHub(labels=[], projects=[])
    assert gh.main(["labels", "--repo", "acme/numo9"], transport=fake, out=io.StringIO()) == 0
    posted = [json.loads(c.body or b"{}")["name"] for c in fake.calls if c.method == "POST"]
    assert set(posted) == {label["name"] for label in gh.load_labels()}


def test_board_created_with_sla_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    fake = FakeGitHub(labels=[], projects=[])
    out = io.StringIO()
    assert gh.main(["board", "--owner", "acme"], transport=fake, out=out) == 0
    names = [
        json.loads(c.body or b"{}")["variables"].get("name")
        for c in fake.calls
        if b"createProjectV2Field" in (c.body or b"")
    ]
    assert set(names) >= gh.SLA_FIELDS
    assert "manual step: view Triage" in out.getvalue()


def test_board_existing_fields_are_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    fields = [{"name": f["name"]} for f in gh.load_board()["fields"]]
    fake = FakeGitHub(
        labels=[], projects=[{"id": "P9", "title": "Hypercare", "fields": {"nodes": fields}}]
    )
    out = io.StringIO()
    assert gh.main(["board", "--owner", "acme"], transport=fake, out=out) == 0
    assert not [c for c in fake.calls if b"mutation" in (c.body or b"")]
    assert "board: 0 field(s) to add" in out.getvalue()


def test_no_token_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert (
        gh.main(["labels", "--repo", "a/b"], transport=FakeGitHub([], []), out=io.StringIO()) == 2
    )
