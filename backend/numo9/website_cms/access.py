"""Who may edit the website CMS (Q-03-T04).

The CMS lives in the Django admin, which only platform staff reach (``is_staff``, A-01-T15).
``can_edit`` is the single check every CMS admin screen asks.
"""

from __future__ import annotations

from typing import Any


def can_edit(user: Any) -> bool:
    """Whether ``user`` may open and change the website CMS."""
    return bool(getattr(user, "is_active", False) and getattr(user, "is_staff", False))
