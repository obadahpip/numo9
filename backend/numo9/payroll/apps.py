from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PayrollConfig(AppConfig):
    """Payroll — Canada (Component N). N-12 adds the CRA payroll tables as versioned data: the
    edition template, ``PayrollEdition`` and its figures, the upload parser and validators, the
    activation service and the edition resolver (ADR-0014)."""

    name = "numo9.payroll"
    label = "payroll"
    verbose_name = _("Payroll")
