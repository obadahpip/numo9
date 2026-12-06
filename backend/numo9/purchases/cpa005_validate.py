"""CPA 005 layout validator (E-06-T05): checks an EFT file against the Standard 005 layout — an
internal tool for support and for testing bank-specific variants; ``manage.py validate_cpa005
<file>…`` runs it.

Since N-06-T11 this is the shared EFT service's validator (``numo9.eft.validator``, documented in
docs/payments/cpa005.md §8): the same checks for payroll direct-deposit and supplier files —
record lengths and ASCII, A / C·D / Z order, record counts, the header's originator ID and file
creation number in every record, numeric fields, ``0YYDDD`` dates, CAD / USD, each used segment's
amount, institution ID, account and payee, unused segments only at the end, trailer totals and
counts, E / F corrections zero. ``validate(content)`` → the problems (empty when valid).
"""

from __future__ import annotations

from numo9.eft.layout import CURRENCIES
from numo9.eft.service import Problem, split_records, validate

__all__ = ["CURRENCIES", "Problem", "split_records", "validate"]
