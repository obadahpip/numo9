from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class RoeConfig(AppConfig):
    """Record of Employment data (N-09, Payroll — Canada). N-09-T01 documents the ROE blocks,
    reason codes and pay-period lookback as data (``data/roe_reference.json``,
    docs/payroll/roe.md); N-09-T02 adds the reference tables seeded from it and the ``ROE``
    record with its insurable earnings by pay period (block 15C) and payments (blocks 17, 19).
    N-09-T05 validates it block by block, T06 exports the ROE Web XML and the printable summary,
    T07 adds the workflow (ready, submit, amended ROE) and the hourly due / overdue reminders."""

    name = "numo9.roe"
    label = "roe"
    verbose_name = _("Records of Employment")

    def ready(self) -> None:
        # Notification events and texts of the reminders (N-09-T07).
        from . import reminders  # noqa: F401
