"""glossary_lint — forbidden terms per locale (X-01-T16). Logic and options:
backend/tools/glossary_lint.py; fr-CA list: i18n/glossary_forbidden_fr-CA.toml; en-CA list:
backend/tools/glossary.toml.

    python scripts/i18n/glossary_lint.py [--locale fr-CA] [--json …] [--po …] [--template …]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from tools.glossary_lint import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
