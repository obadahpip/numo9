"""Worker lifecycle signals (M-04-T03), sent by ``numo9.people.lifecycle`` inside the change's
transaction:

- ``worker_hired(worker, day)`` — activation of a draft (day = hire date) and rehire (day = the
  rehire day);
- ``worker_terminated(worker, day, reason)`` — termination (day = the last day of work).

A worker imported already employed (M-01-T15) sends nothing: it is existing staff, not a hire.
Receivers start background jobs (``start_job`` sends after commit), never heavy work inline.
"""

from __future__ import annotations

import django.dispatch

worker_hired = django.dispatch.Signal()
worker_terminated = django.dispatch.Signal()
