"""Gunicorn settings read from the image's working directory (S-04-T04).

The command line (Dockerfile) keeps bind / workers / access log. This file only sets up
prometheus_client's **multiprocess mode** for django-prometheus: every worker writes its samples
to ``PROMETHEUS_MULTIPROC_DIR`` and ``/metrics/django`` aggregates them (numo9.ops.scrape). The
directory is emptied when the master starts (stale samples of a previous run would be counted)
and a dead worker's live gauges are dropped.
"""

from __future__ import annotations

import os
import shutil
from typing import Any

# A private directory of the container (one app per container; not a shared /tmp).
MULTIPROC_DIR = os.environ.setdefault(
    "PROMETHEUS_MULTIPROC_DIR",
    "/tmp/numo9-prometheus",  # noqa: S108
)


def on_starting(server: Any) -> None:
    shutil.rmtree(MULTIPROC_DIR, ignore_errors=True)
    os.makedirs(MULTIPROC_DIR, exist_ok=True)


def child_exit(server: Any, worker: Any) -> None:
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)  # type: ignore[no-untyped-call]
