"""Permissions of the adjusted trial balance (K-10): no new ones.

Reading the adjusted trial balance and the proposed adjustments is running a report
(``reports.reports.view``, feature ``accounting.reports.read``); writing, discarding and posting
adjustments is writing manual journals (``accounting.journals.post``, feature
``accounting.journals.write``) — approval stays C-04's (``accounting.journals.approve`` and the
approver's limit).
"""

from __future__ import annotations

from numo9.ledger.permissions import JOURNALS_POST
from numo9.reports.permissions import REPORTS_VIEW

READ_FEATURE = "accounting.reports.read"
WRITE_FEATURE = "accounting.journals.write"

__all__ = ["JOURNALS_POST", "READ_FEATURE", "REPORTS_VIEW", "WRITE_FEATURE"]
