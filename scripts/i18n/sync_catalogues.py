"""sync_catalogues — extract, merge, flag stale French, emit XLIFF 2.0 (X-01-T13, ADR-0021).

    python scripts/i18n/sync_catalogues.py                 # merge state + write build/i18n/*.xlf
    python scripts/i18n/sync_catalogues.py --extract       # formatjs + makemessages first
    python scripts/i18n/sync_catalogues.py --import build/i18n/frontend.fr-CA.xlf
    python scripts/i18n/sync_catalogues.py --surface frontend --no-xliff

State: i18n/state/<surface>.json (committed): per key the hash of the English the French was
made from, the hash of that French, and missing / translated / needs_review / approved. Changing
an English string marks its French needs_review. Logic: backend/tools/i18n_sync.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from tools import i18n_sync  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--extract", action="store_true", help="run formatjs + makemessages first")
    parser.add_argument("--import", dest="xliff", type=Path, help="frontend XLIFF from translators")
    parser.add_argument("--surface", choices=sorted(i18n_sync.SURFACES), action="append")
    parser.add_argument("--no-xliff", action="store_true", help="do not write build/i18n/*.xlf")
    args = parser.parse_args(argv)

    if args.extract:
        i18n_sync.extract()
    if args.xliff:
        written = i18n_sync.import_frontend_xliff(args.xliff.read_text(encoding="utf-8"))
        print(f"imported {written} French message(s) into frontend/messages/fr-CA.json")
    report = i18n_sync.sync(
        args.surface or list(i18n_sync.SURFACES),
        xliff_dir=None if args.no_xliff else i18n_sync.XLIFF_DIR,
    )
    for surface, numbers in report.items():
        summary = ", ".join(f"{name} {count}" for name, count in numbers.items())
        print(f"{surface}: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
