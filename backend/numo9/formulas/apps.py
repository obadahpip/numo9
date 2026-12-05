from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class FormulasConfig(AppConfig):
    """Formula Registry (H-11, ADR-0014): versioned, approved formulas as data, evaluated by a
    whitelisted Decimal evaluator; reused by FN-04, H-12, H-13 and FN-05."""

    name = "numo9.formulas"
    label = "formulas"
    verbose_name = _("Formula Registry")
