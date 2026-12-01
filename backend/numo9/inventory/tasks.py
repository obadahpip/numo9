"""Celery tasks of the inventory app (found by Celery's autodiscovery of ``tasks`` modules)."""

from __future__ import annotations

from .recalc import recalculate_costs

__all__ = ["recalculate_costs"]
