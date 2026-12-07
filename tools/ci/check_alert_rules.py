"""Lint Numo9's Prometheus alert rules (S-04-T09) — the checks ``promtool check rules`` does not do,
plus the structural ones it does, so the rules are linted even where promtool isn't installed.

    python tools/ci/check_alert_rules.py [RULES_DIR] [--catalogue docs/operations/slo.md]

Fails (exit 1) when a rule file
  - isn't ``groups: [{name, rules: [...]}]`` YAML, or a group name / alert name repeats;
  - has a rule without ``alert``, ``expr`` or a valid ``for`` duration (``30s``, ``5m``, ``1h``…);
  - has an expression with unbalanced ``()``, ``{}`` or ``[]``;
  - lacks the labels ``severity`` (critical | warning | info | none), ``service``, ``runbook``
    (``RB-nn``) and ``runbook_url`` (ending in ``#rb-nn`` of the same entry), or the annotations
    ``summary``, ``description``, ``metric``, ``threshold``, ``duration`` (= ``for``) and
    ``runbook_url`` (= the label) — every alert message names metric, threshold, duration and
    runbook link (S-04 UI/UX rule);
  - with ``--catalogue``: disagrees with the alert catalogue table of docs/operations/slo.md
    (same alerts, runbook ids, severities and durations, nothing missing on either side).

Needs PyYAML.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

SEVERITIES = frozenset({"critical", "warning", "info", "none"})
DURATION_RE = re.compile(r"^(?:\d+(?:ms|s|m|h|d|w|y))+$")
RUNBOOK_RE = re.compile(r"^RB-(\d{2})$")
REQUIRED_LABELS = ("severity", "service", "runbook", "runbook_url")
REQUIRED_ANNOTATIONS = ("summary", "description", "metric", "threshold", "duration", "runbook_url")
CATALOGUE_ROW_RE = re.compile(
    r"^\|\s*(?P<runbook>RB-\d{2})\s*\|\s*(?P<alert>NUMO9\w+)\s*\|\s*(?P<severity>\w+)\s*\|"
    r".*\|\s*(?P<for>[0-9]+[smhd])\s*\|\s*$"
)
PAIRS = (("(", ")"), ("{", "}"), ("[", "]"))


@dataclass(frozen=True)
class Rule:
    file: str
    group: str
    alert: str
    expr: str
    duration: str
    labels: dict[str, Any]
    annotations: dict[str, Any]


def _balanced(expr: str) -> bool:
    # Quoted strings (label values, regexes) may hold any character.
    bare = re.sub(r'"(?:[^"\\]|\\.)*"', '""', expr)
    stack: list[str] = []
    closing = {close: open_ for open_, close in PAIRS}
    for char in bare:
        if char in "({[":
            stack.append(char)
        elif char in closing and (not stack or stack.pop() != closing[char]):
            return False
    return not stack


def load_rules(directory: Path) -> tuple[list[Rule], list[str]]:
    rules: list[Rule] = []
    errors: list[str] = []
    groups_seen: set[str] = set()
    files = sorted([*directory.glob("*.yml"), *directory.glob("*.yaml")])
    if not files:
        errors.append(f"{directory}: no rule files")
    for path in files:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{path.name}: not YAML ({exc})")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
            errors.append(f"{path.name}: expected a top-level 'groups' list")
            continue
        for group in data["groups"]:
            name = str(group.get("name", ""))
            if not name:
                errors.append(f"{path.name}: a group has no name")
            elif name in groups_seen:
                errors.append(f"{path.name}: group {name!r} repeated")
            groups_seen.add(name)
            for item in group.get("rules") or []:
                if "record" in item:
                    continue  # recording rules: promtool checks them
                rules.append(
                    Rule(
                        file=path.name,
                        group=name,
                        alert=str(item.get("alert", "")),
                        expr=str(item.get("expr", "")),
                        duration=str(item.get("for", "")),
                        labels=dict(item.get("labels") or {}),
                        annotations=dict(item.get("annotations") or {}),
                    )
                )
    return rules, errors


def check_rule(rule: Rule) -> Iterator[str]:
    where = f"{rule.file} · {rule.alert or '(no alert name)'}"
    if not rule.alert:
        yield f"{where}: missing 'alert'"
    if not rule.expr.strip():
        yield f"{where}: missing 'expr'"
    elif not _balanced(rule.expr):
        yield f"{where}: unbalanced brackets in expr"
    if not DURATION_RE.match(rule.duration):
        yield f"{where}: 'for' must be a duration such as 5m (got {rule.duration!r})"
    for label in REQUIRED_LABELS:
        if not str(rule.labels.get(label, "")).strip():
            yield f"{where}: missing label {label!r}"
    for annotation in REQUIRED_ANNOTATIONS:
        if not str(rule.annotations.get(annotation, "")).strip():
            yield f"{where}: missing annotation {annotation!r}"
    severity = rule.labels.get("severity")
    if severity and severity not in SEVERITIES:
        yield f"{where}: severity {severity!r} not in {sorted(SEVERITIES)}"
    runbook = str(rule.labels.get("runbook", ""))
    match = RUNBOOK_RE.match(runbook)
    url = str(rule.labels.get("runbook_url", ""))
    if runbook and not match:
        yield f"{where}: runbook label must look like RB-01 (got {runbook!r})"
    elif match and url and not url.endswith(f"#rb-{match.group(1)}"):
        yield f"{where}: runbook_url {url!r} does not point at #rb-{match.group(1)}"
    if url and not url.startswith("https://"):
        yield f"{where}: runbook_url must be an https URL"
    if rule.annotations.get("runbook_url") and rule.annotations["runbook_url"] != url:
        yield f"{where}: runbook_url annotation differs from the label"
    if rule.annotations.get("duration") and str(rule.annotations["duration"]) != rule.duration:
        yield f"{where}: duration annotation {rule.annotations['duration']!r} != for"


def parse_catalogue(text: str) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    for line in text.splitlines():
        match = CATALOGUE_ROW_RE.match(line.strip())
        if match:
            rows[match["alert"]] = {
                "runbook": match["runbook"],
                "severity": match["severity"],
                "for": match["for"],
            }
    return rows


def check_catalogue(rules: list[Rule], catalogue: dict[str, dict[str, str]]) -> Iterator[str]:
    by_name = {rule.alert: rule for rule in rules}
    for name in sorted(catalogue.keys() - by_name.keys()):
        yield f"catalogue: {name} has no alert rule"
    for name in sorted(by_name.keys() - catalogue.keys()):
        yield f"{by_name[name].file} · {name}: not in the alert catalogue (slo.md)"
    for name in sorted(catalogue.keys() & by_name.keys()):
        rule, row = by_name[name], catalogue[name]
        if rule.labels.get("runbook") != row["runbook"]:
            yield f"{name}: runbook {rule.labels.get('runbook')} != catalogue {row['runbook']}"
        if rule.labels.get("severity") != row["severity"]:
            yield f"{name}: severity {rule.labels.get('severity')} != catalogue {row['severity']}"
        if rule.duration != row["for"]:
            yield f"{name}: for {rule.duration} != catalogue {row['for']}"


def check(directory: Path, catalogue_path: Path | None = None) -> list[str]:
    rules, errors = load_rules(directory)
    names: set[str] = set()
    runbooks: dict[str, str] = {}
    for rule in rules:
        errors.extend(check_rule(rule))
        if rule.alert in names:
            errors.append(f"{rule.file}: alert {rule.alert!r} defined twice")
        names.add(rule.alert)
        runbook = str(rule.labels.get("runbook", ""))
        if runbook and runbooks.setdefault(runbook, rule.alert) != rule.alert:
            errors.append(f"{rule.alert}: runbook {runbook} already used by {runbooks[runbook]}")
    if catalogue_path is not None:
        catalogue = parse_catalogue(catalogue_path.read_text(encoding="utf-8"))
        if not catalogue:
            errors.append(f"{catalogue_path}: no alert catalogue rows found")
        errors.extend(check_catalogue(rules, catalogue))
    return errors


def main(argv: list[str]) -> int:
    args = list(argv)
    catalogue = None
    if "--catalogue" in args:
        index = args.index("--catalogue")
        catalogue = Path(args[index + 1])
        del args[index : index + 2]
    directory = Path(args[0]) if args else Path("infra/monitoring/prometheus/rules")
    errors = check(directory, catalogue)
    for error in errors:
        print(f"check_alert_rules: {error}")
    if errors:
        return 1
    rules, _ = load_rules(directory)
    print(f"check_alert_rules: OK ({len(rules)} alert rules)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
