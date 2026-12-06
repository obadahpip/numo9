"""Tenancy signals.

- ``invitation_accepted`` (``sender=Invitation``, ``invitation``, ``user``) — sent inside the
  acceptance transaction once the membership exists (A-02-T09 service). Employee self-service
  (M-06-T11) links the worker an invitation was sent for; a receiver that raises rolls the
  acceptance back.
"""

from __future__ import annotations

import django.dispatch

invitation_accepted = django.dispatch.Signal()
