# UAT scripts — Components T and S · Migration importer, infrastructure and security

The Xero importer (T-01) and the infrastructure deliverables: hosting and data residency,
security baseline, monitoring, backups and restore, multi-tenant scale (S). The Plan's S and T
cards are grouped: their own criteria are keyed S-01 and T-01 (first IDs); S-02, S-03, S-04,
S-05 and S-06 rows quote the phase-plan cards. T-02 (this UAT), T-03 (training), T-04
(documentation) and T-05 (go-live) are accepted outside the sheet.

**Status when these scripts were written:** T-01, S-04 and S-05 (Phase 5) were not on `main`;
their steps follow the phase-plan wording and their CI evidence is attached once it exists.
S-01, S-02, S-03 and S-06 are on `main`. References: `docs/operations/runbook.md`,
`docs/security/security-baseline.md`, `docs/security/data-residency-register.md`,
`docs/perf/baseline-report.md`, `docs/adr/0005-partitioning-strategy.md`. Data set and
conventions: [UAT test scripts](index.md).

## T-01 · Xero importer (grouped card T-01 … T-05)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| T-01-AC1 | TB difference 0.00 for Profitex and the pilot client | 1. In a fresh staging organisation for Profitex, run the Xero import wizard with Profitex's Xero exports (contacts, chart, trial balance, invoices, bills, bank, fixed assets); review the proposed corrections (mis-typed accounts, the 820 Sales Tax account) and finalise.<br>2. Compare the Numo9 trial balance at the conversion date with Xero's trial balance export.<br>3. Repeat for the pilot client. | Profitex and pilot Xero exports (client-supplied; T-02-T06 dry runs).<br>Steps follow the plan (T-01 not on `main` when written). | The trial balance difference is 0.00 for both organisations; re-importing the same files changes nothing; Xero tax rates map to effective-dated Numo9 codes; every account has a GIFI suggestion and fixed assets a CCA class suggestion. | gap-15 |
| T-01-AC2 | exceptions engine report produced on import | 1. After finalising the Profitex import open `/o/<org>/accounting/assurance` and the import's summary. | Steps follow the plan (T-01 not on `main` when written); the engine side: `backend/tests/test_assurance_teardown.py`. | The exceptions report is produced automatically on import and lists what the teardown found (negative petty cash, journal-only expenses, exempt defaults, missing BN / lock date, unmapped GIFI) for the client to fix. | gap-36, gap-59 |

## S-01 · Repository, CI/CD, environments (grouped card S-01 … S-06)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| S-01-AC1 | 500 organisations × 100k lines reporting p95 < 3 s on staging data | 1. GMA generates the scale fixture on staging (`manage.py make_fixture_practice --orgs 500 --lines 100000`) and runs the nightly 500-organisation k6 run.<br>2. Read the run report (`docs/perf/baseline-report.md` format) and open a 12-month P&L in one of those organisations. | Automated: `backend/tests/test_scale_fixture_practice.py` | The report shows reporting p95 < 3 s across the 500 organisations; the on-screen report renders within 3 s. Attach the report. | — |
| S-01-AC2 | restore drill within 1 hour | 1. GMA runs the timed restore drill from the runbook: restore the latest backup (pgBackRest full + WAL) to a new instance, point a staging copy at it, verify.<br>2. Record start and end times and the checks. | Steps follow the plan (S-05 not on `main` when written). | The restore completes and is verified (row counts, latest posting, audit chain `audit_verify`) within one hour; production is never overwritten. Attach the drill log. | — |

## S-02 · Hosting and data residency

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| S-02-AC1 | all personal and financial data stored in the agreed region (servers, object storage, backups); TLS with Caddy; reproducible via IaC; GMA access only under the Agreement's safeguards (phase plan S-02, ADR-0002) | 1. Open `docs/security/data-residency-register.md` and the hosting ADR (ADR-0002).<br>2. Check each listed store (database, object storage buckets, backups, email provider) in the provider console against the register.<br>3. Check the SSH access log of a GMA session. | Register and ADR as the client approved them. | Every store holding personal or financial data is in the region the register names; certificates valid; the infrastructure is defined in the repository; GMA access is audited and least-privilege. | — |

## S-03 · Security baseline

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| S-03-AC1 | TLS / HSTS / CSP, CSRF, secure cookies, secrets never in Git, encrypted sensitive fields with rotation, zero high findings in ZAP / pip-audit / npm audit / gitleaks (phase plan S-03) | 1. Open the latest CI security jobs (ZAP baseline, pip-audit, pnpm audit, gitleaks).<br>2. Check the response headers of `/o/<org>/home` on staging; sign in 11 times with a wrong password. | Automated: `backend/tests/test_security_headers.py` | 0 high findings in every scanner; CSP, HSTS, X-Frame-Options and secure / HttpOnly cookies on every response; the 11th failed login is refused (address locked for 15 minutes); SIN / bank fields are ciphertext in the database. | — |

## S-04 · Monitoring and logging

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| S-04-AC1 | alert rules for availability, errors, latency, queues, database, backups, Stripe webhooks, the tax-payment provider, import failures and certificate expiry fire on test incidents; synthetic golden-path checks; no SIN, bank or card numbers in logs, org_id and request_id on every line (phase plan S-04) | 1. GMA triggers test incidents on staging (stop a worker, fail a webhook, expire a test certificate).<br>2. Watch the alert channel and the dashboards; search the logs for a SIN entered in M-01-AC1. | Steps follow the plan (S-04 not on `main` when written); log masking: `backend/tests/test_log_scrubbing.py`. | Each incident raises its alert with the runbook link; the synthetic checks show the golden paths green again after recovery; the SIN never appears in logs (masked); each log line carries org_id and request_id. | — |

## S-05 · Backups and retention

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| S-05-AC1 | full weekly + incremental daily + continuous WAL archiving, object-storage backups encrypted, yearly archives kept ≥ 6 years, backups in the agreed region; console page with backup status and the last drill (phase plan S-05) | 1. Open the console's backup status page and the backup provider's listing.<br>2. Check the retention configuration and the encryption keys. | Steps follow the plan (S-05 not on `main` when written). | The last full, incremental and WAL backups are recent and successful; retention keeps yearly archives six years; backups are encrypted and in the agreed region; the last restore drill is shown with its duration. | — |

## S-06 · Multi-tenant scale

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| S-06-AC1 | PgBouncer pooling, partitioned posting and audit tables, per-organisation rate limit (default 600 req/min, burst 100, per package), usage metering that never blocks a request (phase plan S-06) | 1. Run the rate-limit script against one organisation's API (GMA, k6) above 600 requests a minute; watch another organisation's requests at the same time.<br>2. Open the CI runs of the partition and pooling tests. | Automated: `backend/tests/test_rate_limit.py` | The flooded organisation gets 429 with Retry-After while the other organisation is unaffected; the app shows the "too many requests" wait message; posting and audit tables are partitioned (ADR-0005) and 500 concurrent connections are served through PgBouncer. | — |
