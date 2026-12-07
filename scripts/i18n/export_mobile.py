"""export_mobile — the mobile apps' catalogues from the web app's (X-01-T25, ADR-0021).

    python3 scripts/i18n/export_mobile.py            # write mobile/locales/{en-CA,fr-CA}.json
    python3 scripts/i18n/export_mobile.py --check    # exit 1 if they are stale

One source of truth: the ICU JSON of frontend/messages. mobile/i18n.config.json names the
namespaces the apps use; the export copies them unchanged (same keys, same ICU messages) into
mobile/locales/<locale>.json, which the Phase 7 apps bundle (mobile/src/i18n/contract.ts). A
French message still equal to the English stays so — the missing-key report and the release gate
(backend/tools/i18n_report.py, surface "mobile") count it as missing, and check_icu validates the
mobile catalogues like the web ones.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MESSAGES = ROOT / "frontend" / "messages"
MOBILE = ROOT / "mobile"
CONFIG = MOBILE / "i18n.config.json"
OUT = MOBILE / "locales"


def export(config: dict[str, Any], messages: Path = MESSAGES) -> dict[str, str]:
    """``{locale: file text}`` of the mobile catalogues."""
    files: dict[str, str] = {}
    for locale in config["locales"]:
        catalogue = json.loads((messages / f"{locale}.json").read_text(encoding="utf-8"))
        unknown = [ns for ns in config["namespaces"] if ns not in catalogue]
        if unknown:
            raise SystemExit(f"error: {locale}.json has no namespace {', '.join(unknown)}")
        picked = {ns: catalogue[ns] for ns in sorted(config["namespaces"])}
        files[locale] = json.dumps(picked, ensure_ascii=False, indent=2) + "\n"
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--messages", type=Path, default=MESSAGES)
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    files = export(config, args.messages)
    stale = [
        locale
        for locale, text in files.items()
        if not (args.out / f"{locale}.json").exists()
        or (args.out / f"{locale}.json").read_text(encoding="utf-8") != text
    ]
    if args.check:
        if stale:
            print(
                f"mobile/locales stale for {', '.join(stale)}: run export_mobile.py",
                file=sys.stderr,
            )
            return 1
        print("mobile/locales: current")
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    for locale, text in files.items():
        (args.out / f"{locale}.json").write_text(text, encoding="utf-8")
    keys = sum(1 for _ in _leaves(json.loads(files[config["locales"][0]])))
    print(f"mobile/locales: {len(files)} locale(s), {keys} messages")
    return 0


def _leaves(tree: Any) -> Any:
    for value in tree.values():
        if isinstance(value, dict):
            yield from _leaves(value)
        else:
            yield value


if __name__ == "__main__":
    sys.exit(main())
