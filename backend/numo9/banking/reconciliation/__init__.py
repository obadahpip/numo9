"""Optional reconciliation (F-05): match statement lines to ledger lines, when people want to.

Reconciliation is a per-account opt-in (``settings``) and never gates anything: posting,
payments, reports and payroll read the ledger, not reconciliation state (F-05-T15 proves it).

- ``settings`` — enabled flag, opening reconciled balance and date, date window (F-05-T03);
- ``suggestions`` — ranked match suggestions for a statement line (F-05-T04, F-06-T04);
- ``matching`` — match / unreconcile (F-05-T05, T09);
- ``find`` — find & match against open invoices, bills and unreconciled ledger lines (T06);
- ``split`` — a statement line = matched portion + a new spend / receive (T07);
- ``create`` — create a transaction from a line, matched at once (T08);
- ``report`` — the reconciliation report (T10);
- ``api`` — ``/api/v1/o/<org>/bank-accounts/<id>/reconcile/*`` (T11).
"""
