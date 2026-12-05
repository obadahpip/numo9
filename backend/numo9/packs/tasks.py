"""Celery tasks of management packs (K-06-T06), found by Celery's autodiscovery."""

from .generator import generate_pack_job

__all__ = ["generate_pack_job"]
