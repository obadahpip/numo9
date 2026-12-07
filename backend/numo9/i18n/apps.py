from django.apps import AppConfig


class I18nConfig(AppConfig):
    """Localisation (A-10-T14, X-01): locale resolution, formats, reports. No models."""

    name = "numo9.i18n"
    label = "i18n"
    verbose_name = "Localisation"
