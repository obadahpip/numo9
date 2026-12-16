from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class MobileConfig(AppConfig):
    """The native Numo9 app (Y-01, Phase 7): the phones and tablets people are signed in on, the
    app's first-party OAuth client, the app's start-up configuration (minimum versions, flags,
    links) and the devices push notifications go to — platform records about a person, no
    organisation's data."""

    name = "numo9.mobile"
    label = "mobile"
    verbose_name = _("Mobile app")

    def ready(self) -> None:
        from . import auth  # noqa: F401  (registers the OpenAPI security scheme of app tokens)
