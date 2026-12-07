from django.apps import AppConfig


class GoLiveConfig(AppConfig):
    """Go-live (T-05): the cut-over checklist and the parallel-run reconciliation report."""

    name = "numo9.golive"
    label = "golive"
    verbose_name = "Go-live"
