from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class RemittancesConfig(AppConfig):
    """Source-deduction remittances (N-07, People: Payroll — Canada).

    N-07-T02 adds the organisation's remitter profile per RP program account
    (``RemitterProfile``: remitter type and effective dates)."""

    name = "numo9.remittances"
    label = "remittances"
    verbose_name = _("Remittances")
