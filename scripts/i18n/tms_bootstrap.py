"""tms_bootstrap — create the Weblate project and components for Numo9 (X-01-T02, ADR-0021).

    NUMO9_TMS_URL=https://translate.staging.numo9.ca NUMO9_TMS_TOKEN=… \
        python scripts/i18n/tms_bootstrap.py --repo https://github.com/<owner>/numo9.git

    python scripts/i18n/tms_bootstrap.py --dry-run    # print the API calls, send nothing

    python scripts/i18n/tms_bootstrap.py --glossary-only   # X-02-T04: refresh the glossary

Idempotent: an existing project or component is left as it is. Components (numo9.i18n.tms):
``frontend`` (ICU JSON, frontend/messages/*.json, en-CA as template, ICU checks) and ``backend``
(gettext, backend/locale/*/LC_MESSAGES/django.po). Weblate pulls ``--branch`` (main) and pushes
translators' commits to ``weblate/<component>`` with the bot account, opening a pull request.
The fr-CA glossary (docs/i18n/glossary_fr-CA.csv, X-02-T04) is validated and uploaded to the
``glossary-fr-ca`` component (replace) on every run.
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from numo9.i18n.tms import (  # noqa: E402
    COMPONENTS,
    GLOSSARY,
    WeblateClient,
    component_payload,
    dumps,
)
from tools import glossary_csv  # noqa: E402


def glossary_bytes() -> bytes:
    """The TMS import file of the glossary; raises SystemExit if the glossary is invalid."""
    terms = glossary_csv.load()
    errors = glossary_csv.validate(terms)
    if errors:
        raise SystemExit("glossary invalid: " + "; ".join(errors[:5]))
    rows = glossary_csv.tms_rows(terms)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=("source", "target", "explanation"))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=os.environ.get("NUMO9_TMS_REPO", ""))
    parser.add_argument("--push", default="", help="push URL (default: --repo)")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--project", default=os.environ.get("NUMO9_TMS_PROJECT", "numo9"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--glossary-only", action="store_true", help="only upload the glossary")
    args = parser.parse_args(argv)
    glossary = glossary_bytes()
    terms = glossary.count(b"\n") - 1
    if args.glossary_only and args.dry_run:
        print(f"POST /api/translations/{args.project}/{GLOSSARY.slug}/fr_CA/file/ ({terms} rows)")
        return 0
    if not args.repo and not args.glossary_only:
        parser.error("--repo (or NUMO9_TMS_REPO) is required")
    push = args.push or args.repo

    if args.dry_run:
        print(f"POST /api/projects/ {{'slug': {args.project!r}}}")
        for component in COMPONENTS:
            payload = component_payload(component, repo=args.repo, branch=args.branch, push=push)
            print(f"POST /api/projects/{args.project}/components/\n{dumps(payload)}")
        print(f"POST /api/translations/{args.project}/{GLOSSARY.slug}/fr_CA/file/ ({terms} rows)")
        return 0

    url, token = os.environ.get("NUMO9_TMS_URL", ""), os.environ.get("NUMO9_TMS_TOKEN", "")
    if not url or not token:
        print("error: set NUMO9_TMS_URL and NUMO9_TMS_TOKEN", file=sys.stderr)
        return 2
    client = WeblateClient(base_url=url, token=token, project=args.project)
    client.ensure_project("Numo9", web="https://numo9.ca")
    if not args.glossary_only:
        for component in COMPONENTS:
            created = client.ensure_component(
                component, repo=args.repo, branch=args.branch, push=push
            )
            print(f"component {component.slug}: {created.get('web_url', 'ok')}")
    client.ensure_glossary()
    result = client.upload_glossary(glossary)
    accepted = result.get("accepted", "?")
    print(f"glossary {GLOSSARY.slug}: {terms} rows uploaded ({accepted} accepted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
