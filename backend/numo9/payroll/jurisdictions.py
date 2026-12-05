"""Payroll jurisdictions (N-12): the federal government and the 13 provinces and territories.

A payroll edition (``numo9.payroll.models.PayrollEdition``) holds the tax figures of every
jurisdiction: the federal brackets and constants (T4127), and per province or territory its own
brackets and constants (T4127 for the 12 jurisdictions the CRA administers; Revenu Québec's
TP-1015.F for Quebec). The province codes are Canada Post's, as in organisation settings
(``numo9.orgsettings.validators.Province``).
"""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

FEDERAL = "FED"


class Jurisdiction(models.TextChoices):
    FED = FEDERAL, _("Federal")
    AB = "AB", _("Alberta")
    BC = "BC", _("British Columbia")
    MB = "MB", _("Manitoba")
    NB = "NB", _("New Brunswick")
    NL = "NL", _("Newfoundland and Labrador")
    NS = "NS", _("Nova Scotia")
    NT = "NT", _("Northwest Territories")
    NU = "NU", _("Nunavut")
    ON = "ON", _("Ontario")
    PE = "PE", _("Prince Edward Island")
    QC = "QC", _("Quebec")
    SK = "SK", _("Saskatchewan")
    YT = "YT", _("Yukon")


#: The 13 provinces and territories, in code order.
PROVINCES: tuple[str, ...] = tuple(code for code in Jurisdiction.values if code != FEDERAL)
#: Every jurisdiction a complete edition covers: federal + the 13.
ALL_JURISDICTIONS: tuple[str, ...] = (FEDERAL, *PROVINCES)
#: Quebec: provincial tax from Revenu Québec (TP-1015.F), QPP / QPIP instead of CPP, Quebec EI.
QUEBEC = "QC"
