"""The registry's seed (W-02-T25): Numo9's three first apps, from the manifests shipped in
``numo9/companion_apps/manifests/``:

- **Numo9 Bank** (``bank.json``) — available: statement lines through ``BankStatementSource`` via
  the public API (reference stub: ``bank_stub.py``, W-02-T26);
- **Numo9 Receipts** (``receipts.json``) — available: the first-party mobile receipt capture of
  Phase 7 (Y), registered as an app record pointing to the mobile apps;
- **Numo9 Commerce** (``commerce.json``) — **planned**: "Coming soon", never installable until its
  W-03 annex is approved and built.

``seed()`` registers and approves each through the registration service; it is idempotent (an
already registered version is left as it is). Run by ``manage.py seed_companion_apps`` (deploy
step on staging and production).
"""

from __future__ import annotations

from pathlib import Path

from .models import AppVersion
from .registry import register

MANIFESTS = Path(__file__).with_name("manifests")
SEED: tuple[str, ...] = ("bank", "receipts", "commerce")


def seed() -> list[AppVersion]:
    return [register((MANIFESTS / f"{name}.json").read_bytes(), approve=True) for name in SEED]
