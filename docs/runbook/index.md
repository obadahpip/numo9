# Runbook

Procedures for operating Numo9 in production: what to do, in which order, how to check it
worked and how to undo it. Each chapter is written so that an engineer who did not build the
feature can follow it at 3 a.m.

| Chapter | When to open it |
|---|---|
| [Operations runbook (billing, payments, tax-payment incidents)](../operations/runbook.md) | Stripe billing, online payments and tax-payment provider incidents (Phases 0–4) |

Chapters are added here as they are written (T-04-T12 runbook, T-04-T13 cut-over and rollback).

## Conventions

- **Severity:** SEV-1 platform down or data at risk · SEV-2 a module down or wrong figures for
  several organisations · SEV-3 one organisation or a degraded feature · SEV-4 cosmetic.
- **Authorisation:** every production write (deploy, restore, data fix) needs the project lead's
  go-ahead, recorded in the incident or change ticket.
- **Never** paste secrets, SINs, bank numbers or customer data into tickets, chat or this site.
- Commands are shown for the production host layout of ADR-0002 (Docker Compose behind Caddy);
  `<placeholders>` are filled in from the secrets store, never from this page.
