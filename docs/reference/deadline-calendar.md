# Deadline calendar rules (O-04)

The deadline calendar is a **read model** (`numo9.deadlines.Deadline`) regenerated from its
sources. This page is the reference of what it derives and how; the
[accountant guide](../user-guide/deadline-calendar.md) explains the screens.

## Natural key

Each derived deadline has the key `<organisation>:<type>:<registration>:<period start>` (public
ids; `-` without a registration; a source id instead of a period for engagements and custom
entries; suffix `i1` … `i4` for an annual filer's instalments and `rq` for the Revenu Québec
payroll remittance). The key is **unique**: regeneration updates the row of a key, never adds a
second one. G-09 (`taxpayments.downstream.deadline_key`) and N-07
(`remittances.events.natural_key`) publish the same keys.

## Types

| Type | Labels (en-CA / fr-CA) |
|---|---|
| `gst_hst_return`, `gst_hst_payment` | GST/HST return / payment — Déclaration / Paiement de TPS/TVH |
| `qst_return`, `qst_payment` | QST return / payment — Déclaration / Paiement de TVQ |
| `payroll_remittance` | Payroll remittance — Versement des retenues à la source |
| `corp_instalment` | Corporate tax instalment — Acompte provisionnel d’impôt des sociétés |
| `corp_balance_due` | Corporate tax balance due — Solde d’impôt des sociétés |
| `t2` | T2 return — Déclaration T2 |
| `t4`, `t4a`, `t5` | T4 / T4A / T5 slips — Feuillets T4 / T4A / T5 |
| `rl1` | RL-1 slips — Relevés 1 |
| `engagement` | Engagement — Mandat |
| `custom` | Custom — Personnalisée |

## Business-day roll

`DeadlineRule` (platform data, seeded by `deadlines 0002`, `client_confirmed = false` until the
accountant confirms it) gives each type its roll — next business day, previous business day or
none — and whose holidays count: `FED` for the CRA; `FED` + `QC` for QST and RL-1; `ORG` stands
for the organisation's province. Holidays come from the N-13 statutory holiday tables
(`numo9.holidays`, holiday date and observed day). A year without a calendar rolls weekends only
and the deadline says `holidays_checked = false`.

`due_at` is 23:59:59 of the rolled date in the organisation's time zone: a deadline is **overdue**
once the current time is past it.

## Statuses

`filed` and `paid` come from the sources (filing period or return filed; G-09 obligation paid,
filing period paid, N-07 remittance paid; N-08 slip filing; engagement completed or billed) and
stay once set. Otherwise `overdue` (past `due_at`), `due_soon` (within 14 days) or `upcoming` —
computed again on every API read.

## Regeneration

- **Events** — a filing frequency switch, a custom period, a stop / restart, a return marked
  filed, a remitter profile change, a remittance computed or paid, a confirmed corporate
  computation, an engagement saved, a slip filing, a tax obligation or payment saved: each
  enqueues `numo9.deadlines.regenerate` for the organisation, debounced to one job per
  30-second window; a G-09 payment marks its deadline paid at once.
- **Nightly** — `numo9.deadlines.regenerate_all` (03:37 Toronto) regenerates every organisation
  and records the run; `/metrics/deadlines` serves `calendar_regen_seconds`,
  `calendar_regen_changes{kind}`, `calendar_regen_errors` and `calendar_deadlines{status}`
  (Grafana: `infra/monitoring/grafana/deadlines-dashboard.json`).
- **Upsert** — by natural key; a row that differs is updated, an identical one untouched (a second
  regeneration changes nothing); a derived deadline its source no longer implies is removed only
  while not filed or paid. Custom entries are never touched.

## APIs

| Route | Purpose |
|---|---|
| `GET /api/v1/practice/deadlines` | Range (≤ 400 days) and filters organisation, group, staff, type, status, q — the clients the user may access, re-read on every request |
| `POST` / `PATCH` / `DELETE /api/v1/practice/deadlines[/<id>]` | Custom entries (`practice.deadlines.manage`); a derived row answers 409 `deadlines.derived_read_only` |
| `GET` / `POST` / `DELETE /api/v1/practice/deadlines/ical` | The member's own iCal feed |
| `GET /ical/<token>.ics` | The feed (read-only token, revocable; 404 once revoked) |
| `GET /api/v1/o/<org>/deadlines` | The organisation's own deadlines (dashboard widget, client portal) |
| `GET /api/v1/o/<org>/dashboard/widgets/deadline_calendar` | The K-05 mini-calendar widget |
