"""Shared helpers for the companion-app tests (W-02)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

MANIFESTS = Path(__file__).resolve().parents[1] / "numo9" / "companion_apps" / "manifests"


def manifest(name: str = "bank", **changes: Any) -> dict[str, Any]:
    """A shipped manifest (``numo9/companion_apps/manifests/<name>.json``) with ``changes``."""
    data: dict[str, Any] = json.loads((MANIFESTS / f"{name}.json").read_text(encoding="utf-8"))
    data = copy.deepcopy(data)
    data.update(changes)
    return data
