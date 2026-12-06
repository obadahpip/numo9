from __future__ import annotations

from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


def _sweep_transmitter(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import TransmitterSettings

    with org_context(organisation):
        row = TransmitterSettings(organisation=organisation, transmitter_number="MM123456")
        row.save()
        return row


class YearendConfig(AppConfig):
    """Year-end slips (N-08, Payroll — Canada): T4 / T4A / T5 slips and Summaries as CRA e-file
    XML, RL-1 export, employee slip PDFs.

    - ``numo9.yearend.xsd`` — the CRA XML schema bundle per tax year, under ``xsd/<tax year>/``
      with its version manifest (N-08-T02);
    - ``SlipYear``, ``Slip``, ``SlipSummary`` (N-08-T03); ``TransmitterSettings`` (N-08-T04).

    Kept apart from ``numo9.payroll`` and ``numo9.people`` (edited in parallel): year-end reads
    them, they never import year-end."""

    name = "numo9.yearend"
    label = "yearend"
    verbose_name = _("Year-end slips")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["yearend.TransmitterSettings"] = _sweep_transmitter
