from django.apps import AppConfig


class OpsConfig(AppConfig):
    """Production operations (S-04 monitoring, S-05 backups): Prometheus endpoints, the
    console's Operations pages and the records the monitoring and backup jobs report."""

    name = "numo9.ops"
    label = "ops"
    verbose_name = "Operations"
