"""Seeded payroll editions (N-12-T12): the 2026 January and July T4127 editions as JSON files in
``data/editions``, loaded by ``manage.py load_payroll_edition --seed`` (CI fixtures, demo).

**Unconfirmed seed**: every figure carries a note "as confirmed by client/CRA T4127" and the
edition metadata says ``confirmed: no`` with the list of what is estimated, carried forward from
2025 or not loaded. CPP, CPP2, EI, QPP and QPIP are the Numo9 Project Plan §1.7 (2026) figures.
The client confirms or replaces the figures before production use (Agreement 9.1(c)).
"""

from __future__ import annotations

from pathlib import Path

EDITIONS_DIR = Path(__file__).parent / "data" / "editions"
#: In date order (activation order).
SEED_FILES: tuple[Path, ...] = (
    EDITIONS_DIR / "t4127-2026-01.json",
    EDITIONS_DIR / "t4127-2026-07.json",
)
