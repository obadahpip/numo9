"""tms_bootstrap — create the Weblate project and components for Numo9 (X-01-T02, ADR-0021).

    NUMO9_TMS_URL=https://translate.staging.numo9.ca NUMO9_TMS_TOKEN=… \
        python scripts/i18n/tms_bootstrap.py --repo https://github.com/<owner>/numo9.git

    python scripts/i18n/tms_bootstrap.py --dry-run    # print the API calls, send nothing

Idempotent: an existing project or component is left as it is. Components (numo9.i18n.tms):
``frontend`` (ICU JSON, frontend/messages/*.json, en-CA as template, ICU checks) and ``backend``
(gettext, backend/locale/*/LC_MESSAGES/django.po). Weblate pulls ``--branch`` (main) and pushes
translators' commits to ``weblate/<component>`` with the bot account, opening a pull request.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from numo9.i18n.tms import COMPONENTS, WeblateClient, component_payload, dumps  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=os.environ.get("NUMO9_TMS_REPO", ""))
    parser.add_argument("--push", default="", help="push URL (default: --repo)")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--project", default=os.environ.get("NUMO9_TMS_PROJECT", "numo9"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not args.repo:
        parser.error("--repo (or NUMO9_TMS_REPO) is required")
    push = args.push or args.repo

    if args.dry_run:
        print(f"POST /api/projects/ {{'slug': {args.project!r}}}")
        for component in COMPONENTS:
            payload = component_payload(component, repo=args.repo, branch=args.branch, push=push)
            print(f"POST /api/projects/{args.project}/components/\n{dumps(payload)}")
        return 0

    url, token = os.environ.get("NUMO9_TMS_URL", ""), os.environ.get("NUMO9_TMS_TOKEN", "")
    if not url or not token:
        print("error: set NUMO9_TMS_URL and NUMO9_TMS_TOKEN", file=sys.stderr)
        return 2
    client = WeblateClient(base_url=url, token=token, project=args.project)
    client.ensure_project("Numo9", web="https://numo9.ca")
    for component in COMPONENTS:
        created = client.ensure_component(component, repo=args.repo, branch=args.branch, push=push)
        print(f"component {component.slug}: {created.get('web_url', 'ok')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
