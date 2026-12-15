#!/usr/bin/env python3
"""github_hypercare — the hypercare ticketing set-up on GitHub, as code (T-05H-T04).

    python tools/ci/github_hypercare.py check                         # CI: forms ↔ labels ↔ board
    python tools/ci/github_hypercare.py labels --repo owner/repo [--dry-run]
    python tools/ci/github_hypercare.py board --owner owner [--dry-run]

- ``check`` — offline: every issue form in ``.github/ISSUE_TEMPLATE`` parses, names only labels
  defined in ``.github/labels.yml``; the labels the backend relies on (``sev-1..4``,
  ``status/*``, ``type/*``, ``warranty-adjustment``, ``statutory-update``) exist; the board
  definition ``.github/projects/hypercare.yml`` has the SLA fields (Severity, Status, Acknowledge
  by, Resolve by, SLA state). Exit 1 on a problem.
- ``labels`` — creates the labels missing on the repository and updates changed colours or
  descriptions (REST ``/repos/{repo}/labels``). Never deletes a label.
- ``board`` — creates the "Hypercare" Project (GraphQL ``createProjectV2``) under the owner when
  none has that title, then every field of the definition that the project lacks
  (``createProjectV2Field``). Views can't be created through the API; they are listed for the
  manual step.

``--dry-run`` prints the plan and sends nothing but the reads. The token comes from
``GITHUB_TOKEN`` (``repo`` scope for labels, ``project`` for the board). The transport is
injectable (``Send``) so the tests never reach the network.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
GITHUB = ROOT / ".github"
API = "https://api.github.com"

#: Labels the backend (numo9.support.labels) and the status webhook depend on.
REQUIRED_LABELS = frozenset(
    {
        "sev-1",
        "sev-2",
        "sev-3",
        "sev-4",
        "type/defect",
        "type/request",
        "warranty-adjustment",
        "change-request",
        "statutory-update",
        "source/in-app",
        "status/acknowledged",
        "status/in-progress",
        "status/fix-released",
    }
)
REQUIRED_FORMS = frozenset(
    {
        "hypercare-defect.yml",
        "hypercare-request.yml",
        "warranty-adjustment.yml",
        "statutory-update.yml",
    }
)
SLA_FIELDS = frozenset({"Status", "Severity", "Acknowledge by", "Resolve by", "SLA state"})
FIELD_TYPES = {"single_select": "SINGLE_SELECT", "text": "TEXT", "date": "DATE", "number": "NUMBER"}


@dataclass(frozen=True)
class Call:
    method: str
    url: str
    body: bytes | None
    headers: dict[str, str]


Send = Callable[[Call], tuple[int, str]]


def send(call: Call) -> tuple[int, str]:  # pragma: no cover — network
    if not call.url.startswith("https://"):
        raise ValueError("Only https:// is allowed.")
    request = urllib.request.Request(  # noqa: S310 — https only, checked above
        call.url, data=call.body, method=call.method, headers=call.headers
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


# ---- definitions -------------------------------------------------------------------------------


def load_labels(root: Path = GITHUB) -> list[dict[str, str]]:
    data = yaml.safe_load((root / "labels.yml").read_text(encoding="utf-8"))
    return [dict(item) for item in data["labels"]]


def load_board(root: Path = GITHUB) -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load(
        (root / "projects" / "hypercare.yml").read_text(encoding="utf-8")
    )
    return loaded


def load_forms(root: Path = GITHUB) -> dict[str, dict[str, Any]]:
    return {
        path.name: yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in sorted((root / "ISSUE_TEMPLATE").glob("*.yml"))
        if path.name != "config.yml"
    }


def check(root: Path = GITHUB) -> list[str]:
    problems: list[str] = []
    labels = load_labels(root)
    names = [label["name"] for label in labels]
    if len(names) != len(set(names)):
        problems.append("labels.yml: duplicate label names")
    for label in labels:
        colour = str(label.get("color", ""))
        if len(colour) != 6 or any(c not in "0123456789abcdef" for c in colour.lower()):
            problems.append(f"labels.yml: {label['name']}: colour must be 6 hex digits")
        if len(str(label.get("description", ""))) > 100:
            problems.append(f"labels.yml: {label['name']}: description over 100 characters")
    for missing in sorted(REQUIRED_LABELS - set(names)):
        problems.append(f"labels.yml: required label {missing!r} missing")
    forms = load_forms(root)
    for missing in sorted(REQUIRED_FORMS - set(forms)):
        problems.append(f"ISSUE_TEMPLATE: form {missing} missing")
    for name, form in forms.items():
        for key in ("name", "description", "body"):
            if not form.get(key):
                problems.append(f"ISSUE_TEMPLATE/{name}: {key} missing")
        for label in form.get("labels") or []:
            if name in REQUIRED_FORMS and label not in names:
                problems.append(f"ISSUE_TEMPLATE/{name}: label {label!r} not in labels.yml")
        ids = [item.get("id") for item in form.get("body") or [] if item.get("id")]
        if len(ids) != len(set(ids)):
            problems.append(f"ISSUE_TEMPLATE/{name}: duplicate field ids")
    board = load_board(root)
    fields = {field["name"]: field for field in board.get("fields", [])}
    for missing in sorted(SLA_FIELDS - set(fields)):
        problems.append(f"projects/hypercare.yml: SLA field {missing!r} missing")
    for field in fields.values():
        if field.get("type") not in FIELD_TYPES:
            problems.append(f"projects/hypercare.yml: {field['name']}: unknown type")
        if field.get("type") == "single_select" and not field.get("options"):
            problems.append(f"projects/hypercare.yml: {field['name']}: no options")
    severities = fields.get("Severity", {}).get("options", [])
    if severities != ["Sev-1", "Sev-2", "Sev-3", "Sev-4"]:
        problems.append("projects/hypercare.yml: Severity options must be Sev-1…Sev-4")
    return problems


# ---- GitHub ------------------------------------------------------------------------------------


def _headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "numo9-hypercare-setup",
    }


def _json(call: Call, transport: Send) -> tuple[int, Any]:
    status, text = transport(call)
    try:
        return status, json.loads(text) if text else None
    except json.JSONDecodeError:
        return status, None


def label_plan(
    wanted: list[dict[str, str]], existing: list[dict[str, Any]]
) -> list[tuple[str, dict[str, str]]]:
    """(``create`` | ``update``, label) for every label that differs from GitHub."""
    current = {str(item["name"]).lower(): item for item in existing}
    plan: list[tuple[str, dict[str, str]]] = []
    for label in wanted:
        found = current.get(label["name"].lower())
        if found is None:
            plan.append(("create", label))
        elif (str(found.get("color", "")).lower(), found.get("description") or "") != (
            label["color"].lower(),
            label.get("description", ""),
        ):
            plan.append(("update", label))
    return plan


def sync_labels(repo: str, token: str, *, dry_run: bool, transport: Send, out: Any) -> int:
    existing: list[dict[str, Any]] = []
    page = 1
    while True:
        status, body = _json(
            Call(
                "GET", f"{API}/repos/{repo}/labels?per_page=100&page={page}", None, _headers(token)
            ),
            transport,
        )
        if status != 200 or not isinstance(body, list):
            out.write(f"labels: reading {repo} answered {status}\n")
            return 1
        existing.extend(body)
        if len(body) < 100:
            break
        page += 1
    plan = label_plan(load_labels(), existing)
    failures = 0
    for action, label in plan:
        out.write(f"{action} label {label['name']}\n")
        if dry_run:
            continue
        payload = json.dumps(
            {
                "name": label["name"],
                "color": label["color"],
                "description": label.get("description", ""),
            }
        ).encode()
        if action == "create":
            call = Call("POST", f"{API}/repos/{repo}/labels", payload, _headers(token))
        else:
            quoted = urllib.parse.quote(label["name"], safe="")
            call = Call("PATCH", f"{API}/repos/{repo}/labels/{quoted}", payload, _headers(token))
        status, _ = _json(call, transport)
        if status not in (200, 201):
            out.write(f"  failed: {status}\n")
            failures += 1
    out.write(f"labels: {len(plan)} change(s){' (dry run)' if dry_run else ''}\n")
    return 1 if failures else 0


def _graphql(query: str, variables: dict[str, Any], token: str, transport: Send) -> Any:
    status, body = _json(
        Call(
            "POST",
            f"{API}/graphql",
            json.dumps({"query": query, "variables": variables}).encode(),
            _headers(token),
        ),
        transport,
    )
    if status != 200 or not isinstance(body, dict) or body.get("errors"):
        raise RuntimeError(f"GraphQL answered {status}: {body!r}"[:500])
    return body["data"]


OWNER_QUERY = """
query($login: String!) {
  repositoryOwner(login: $login) {
    id
    ... on ProjectV2Owner { projectsV2(first: 100) { nodes { id title fields(first: 50) {
      nodes { ... on ProjectV2FieldCommon { name } } } } } }
  }
}"""
CREATE_PROJECT = """
mutation($owner: ID!, $title: String!) {
  createProjectV2(input: {ownerId: $owner, title: $title}) { projectV2 { id } }
}"""
CREATE_FIELD = """
mutation($project: ID!, $name: String!, $type: ProjectV2CustomFieldType!,
         $options: [ProjectV2SingleSelectFieldOptionInput!]) {
  createProjectV2Field(input: {projectId: $project, name: $name, dataType: $type,
                               singleSelectOptions: $options}) {
    projectV2Field { ... on ProjectV2FieldCommon { id } }
  }
}"""


def sync_board(owner: str, token: str, *, dry_run: bool, transport: Send, out: Any) -> int:
    board = load_board()
    data = _graphql(OWNER_QUERY, {"login": owner}, token, transport)
    node = data.get("repositoryOwner")
    if not node:
        out.write(f"board: owner {owner} not found\n")
        return 1
    projects = (node.get("projectsV2") or {}).get("nodes") or []
    project = next((p for p in projects if p.get("title") == board["title"]), None)
    have: set[str] = set()
    if project is None:
        out.write(f"create project {board['title']}\n")
        project_id = "<new>"
        if not dry_run:
            created = _graphql(
                CREATE_PROJECT, {"owner": node["id"], "title": board["title"]}, token, transport
            )
            project_id = created["createProjectV2"]["projectV2"]["id"]
    else:
        project_id = project["id"]
        have = {f.get("name") for f in (project.get("fields") or {}).get("nodes") or [] if f}
    missing = [field for field in board["fields"] if field["name"] not in have]
    for field in missing:
        out.write(f"create field {field['name']} ({field['type']})\n")
        if dry_run:
            continue
        options = [
            {"name": option, "color": "GRAY", "description": ""}
            for option in field.get("options", [])
        ] or None
        _graphql(
            CREATE_FIELD,
            {
                "project": project_id,
                "name": field["name"],
                "type": FIELD_TYPES[field["type"]],
                "options": options,
            },
            token,
            transport,
        )
    for view in board.get("views", []):
        out.write(f"manual step: view {view['name']} ({view['layout']})\n")
    out.write(f"board: {len(missing)} field(s) to add{' (dry run)' if dry_run else ''}\n")
    return 0


def main(argv: Sequence[str] | None = None, transport: Send = send, out: Any = sys.stdout) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    labels = sub.add_parser("labels")
    labels.add_argument("--repo", required=True)
    labels.add_argument("--dry-run", action="store_true")
    board = sub.add_parser("board")
    board.add_argument("--owner", required=True)
    board.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "check":
        problems = check()
        for problem in problems:
            out.write(f"FAIL {problem}\n")
        out.write(f"hypercare github check: {len(problems)} problem(s)\n")
        return 1 if problems else 0
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        out.write("GITHUB_TOKEN is not set\n")
        return 2
    if args.command == "labels":
        return sync_labels(args.repo, token, dry_run=args.dry_run, transport=transport, out=out)
    return sync_board(args.owner, token, dry_run=args.dry_run, transport=transport, out=out)


if __name__ == "__main__":
    sys.exit(main())
