from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SupportConfig(AppConfig):
    """Hypercare and warranty support (T-05H): in-app "Report a problem" requests mirrored to
    GitHub issues, the SLA timer service, the console support queue, the nightly integrity
    checks, the data-fix framework, production data-access grants, the statutory calendar and
    the warranty register — platform data, reached from the console (and, for a reporter, their
    own requests)."""

    name = "numo9.support"
    label = "support"
    verbose_name = _("Support (hypercare and warranty)")
