"""CI check (S-04-T14): every alert rule has a runbook entry, and every entry has a rule.

    python tools/ci/check_alert_runbooks.py [RULES_DIR] [RUNBOOK_MD]
        (defaults: infra/monitoring/prometheus/rules docs/operations/alerts.md)

Fails (exit 1) when
  - a rule's ``runbook_url`` doesn't point at ``docs/operations/alerts.md#rb-nn``;
  - the runbook has no heading ``## RB-nn · <AlertName> { #rb-nn }`` for that rule (the anchor the
    notification links to), or the heading names another alert;
  - the entry is empty: it must say what the alert **Means** and what to do (``**Act:**``, or
    ``**If …`` for the watchdog);
  - the runbook has an entry no rule uses (a stale entry for a removed alert).

Needs PyYAML (through check_alert_rules).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_alert_rules import load_rules  # noqa: E402

RUNBOOK_PATH = "docs/operations/alerts.md"
HEADING_RE = re.compile(
    r"^## (?P<id>RB-\d{2}) · (?P<alert>\S+) \{ #(?P<anchor>rb-\d{2}) \}\s*$", re.MULTILINE
)


def entries(text: str) -> dict[str, tuple[str, str]]:
    """anchor → (alert named in the heading, body up to the next heading)."""
    found: dict[str, tuple[str, str]] = {}
    matches = list(HEADING_RE.finditer(text))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end() : end]
        if match["id"].lower() != match["anchor"]:
            found[match["anchor"]] = ("<id and anchor differ>", body)
        else:
            found[match["anchor"]] = (match["alert"], body)
    return found


def check(rules_dir: Path, runbook: Path) -> list[str]:
    rules, errors = load_rules(rules_dir)
    if not runbook.exists():
        return [*errors, f"{runbook}: runbook missing"]
    book = entries(runbook.read_text(encoding="utf-8"))
    used: set[str] = set()
    for rule in rules:
        url = str(rule.labels.get("runbook_url", ""))
        path, _, anchor = url.partition("#")
        if not path.endswith(RUNBOOK_PATH) or not anchor:
            errors.append(f"{rule.alert}: runbook_url {url!r} is not {RUNBOOK_PATH}#rb-nn")
            continue
        used.add(anchor)
        if anchor not in book:
            errors.append(f"{rule.alert}: no runbook entry '## … {{ #{anchor} }}' in {runbook}")
            continue
        alert, body = book[anchor]
        if alert != rule.alert:
            errors.append(f"{rule.alert}: entry #{anchor} is headed {alert!r}")
        if "**Means:**" not in body or not re.search(r"\*\*(Act|If)\b", body):
            errors.append(f"{rule.alert}: entry #{anchor} needs '**Means:**' and '**Act:**'")
    for anchor in sorted(book.keys() - used):
        errors.append(f"{runbook}: entry #{anchor} ({book[anchor][0]}) has no alert rule")
    return errors


def main(argv: list[str]) -> int:
    rules_dir = Path(argv[0]) if argv else Path("infra/monitoring/prometheus/rules")
    runbook = Path(argv[1]) if len(argv) > 1 else Path(RUNBOOK_PATH)
    errors = check(rules_dir, runbook)
    for error in errors:
        print(f"check_alert_runbooks: {error}")
    if errors:
        return 1
    print(f"check_alert_runbooks: OK (every alert rule has its entry in {runbook})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
