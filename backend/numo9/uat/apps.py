from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class UatConfig(AppConfig):
    """UAT sign-off sheet (T-02): one run per phase and environment, one row per Plan §3
    acceptance criterion and per §4 gap row, with tester results, evidence, defect links and the
    decision-maker's signature — platform data, reached from the platform console only."""

    name = "numo9.uat"
    label = "uat"
    verbose_name = _("UAT sign-off")
