"""upload_screenshots — attach screenshot context to the TMS units (X-01-T24, ADR-0021).

    python scripts/i18n/upload_screenshots.py [--manifest build/i18n/screenshots/manifest.json]
    python scripts/i18n/upload_screenshots.py --dry-run      # coverage only, nothing sent

Reads the manifest written by frontend/e2e/i18n-screenshot-context.spec.ts, uploads each
screenshot to Weblate (component ``frontend``), attaches it to the units of the keys found on the
page, and writes i18n/screenshots/index.json — ``{"keys": {key: screenshot URL}}`` — which the
translator workbench (X-01-T23) shows. Prints the coverage: keys with a screenshot / all keys
(acceptance target ≥ 90 %). Needs NUMO9_TMS_URL / NUMO9_TMS_TOKEN unless --dry-run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from numo9.i18n.tms import LANGUAGES, WeblateClient  # noqa: E402

MANIFEST = ROOT / "build" / "i18n" / "screenshots" / "manifest.json"
INDEX = ROOT / "i18n" / "screenshots" / "index.json"


def coverage(manifest: dict[str, Any]) -> tuple[int, int]:
    covered = {key for route in manifest["routes"] for key in route["keys"]}
    return len(covered), int(manifest["coverage"]["total"])


def upload(manifest: dict[str, Any], folder: Path, client: WeblateClient) -> dict[str, str]:
    """Upload every screenshot, attach it to its keys; returns key → screenshot URL."""
    index: dict[str, str] = {}
    for route in manifest["routes"]:
        if not route["keys"]:
            continue
        png = (folder / route["png"]).read_bytes()
        shot = client.upload_screenshot("frontend", route["route"], png)
        url = str(shot.get("file_url") or shot.get("url") or "")
        units = []
        for key in route["keys"]:
            unit = client.find_unit("frontend", LANGUAGES["fr-CA"], key)
            if unit is not None:
                units.append(int(unit["id"]))
                index.setdefault(key, url)
        client.attach_units(int(shot["id"]), units)
    return index


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    covered, total = coverage(manifest)
    print(f"screenshot context: {covered} of {total} keys ({covered / max(total, 1):.0%})")
    if args.dry_run:
        return 0
    url, token = os.environ.get("NUMO9_TMS_URL", ""), os.environ.get("NUMO9_TMS_TOKEN", "")
    if not url or not token:
        print("error: set NUMO9_TMS_URL and NUMO9_TMS_TOKEN (or use --dry-run)", file=sys.stderr)
        return 2
    client = WeblateClient(url, token, os.environ.get("NUMO9_TMS_PROJECT", "numo9"))
    index = upload(manifest, args.manifest.parent, client)
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps({"keys": dict(sorted(index.items()))}, indent=1) + "\n", "utf-8")
    print(f"wrote {INDEX.relative_to(ROOT)} ({len(index)} keys)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
