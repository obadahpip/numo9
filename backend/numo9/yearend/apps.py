from __future__ import annotations

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class YearendConfig(AppConfig):
    """Year-end slips (N-08, Payroll — Canada): T4 / T4A / T5 slips and Summaries as CRA e-file
    XML, RL-1 export, employee slip PDFs.

    - ``numo9.yearend.xsd`` — the CRA XML schema bundle per tax year, under ``xsd/<tax year>/``
      with its version manifest (N-08-T02).

    Kept apart from ``numo9.payroll`` and ``numo9.people`` (edited in parallel): year-end reads
    them, they never import year-end."""

    name = "numo9.yearend"
    label = "yearend"
    verbose_name = _("Year-end slips")
