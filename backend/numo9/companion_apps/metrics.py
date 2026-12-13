"""Installation counts for the platform (W-02-T15, U-07 rules).

``install_counts()`` — per app key, the active (installed or suspended) installations of **real**
organisations: demo sandbox installations (``sandbox``, U-07 demo organisations) are never
counted, like demo organisations are left out of every platform metric
(``numo9.demo.exclusions``). The console's registry list and the platform metrics read this.
"""

from __future__ import annotations

from django.db.models import Count

from .models import AppInstallation, InstallStatus


def install_counts() -> dict[str, int]:
    rows = (
        AppInstallation._base_manager.filter(
            deleted_at__isnull=True, sandbox=False, organisation__is_demo=False
        )
        .exclude(status=InstallStatus.UNINSTALLED)
        .values("app__key")
        .annotate(n=Count("pk"))
    )
    return {row["app__key"]: row["n"] for row in rows}
