"""Sandbox organisations of developers (W-01-T29 builds them; T05 needs the test)."""

from __future__ import annotations

from typing import Any


def is_sandbox(organisation: Any) -> bool:
    """A developer sandbox: test-mode keys work there and only there (ADR-0019)."""
    return bool(getattr(organisation, "is_api_sandbox", False))
