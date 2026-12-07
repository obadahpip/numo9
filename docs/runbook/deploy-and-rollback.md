# Deploy, rollback and migrations

How a release reaches production, how to undo it, and the rules every database migration follows.
Automation: `infra/deploy/deploy.sh`, `.github/workflows/deploy-staging.yml` and
`deploy-prod.yml` (`infra/deploy/README.md` in the repository). Hosting: [ADR-0002](../adr/0002-hetzner-helsinki-hosting.md).

## Normal release { #release }

1. **Tag** a commit on `main`: `git tag v1.2.3 && git push origin v1.2.3`. Release candidates use
   `v1.2.3-rc.1` and stop at staging.
2. **Staging** deploys by itself: images are built once and pushed to GHCR, then `deploy.sh`
   runs on the staging host: pull → migrate (new tag) → switch services → health gate → record
   the tag. The docs site and PDF set are built for the tag in parallel (`docs-release.yml`).
3. **Check staging**: the smoke suite (`frontend/smoke/`, `pnpm --filter @numo9/frontend run
   test:smoke` with `SMOKE_BASE_URL` set to staging) plus any manual checks the release notes list.
4. **Production** waits for the **project lead's approval** in GitHub (Environment
   `production`). Only after approval does the job receive the production secrets. It runs the
   same `deploy.sh` with the **same images** that staging ran — nothing is rebuilt.
5. **After the deploy**: run the production smoke suite against the smoke organisation
   (created once with `manage.py seed_smoke_org --email <smoke user>`; it prints `SMOKE_ORG`); watch
   the monitoring dashboard for 30 minutes (error rate, latency, queue lag).

`deploy.sh` exit codes: **0** deployed and healthy · **1** failed and safe (rolled back, or
stopped before switching) · **2** usage or configuration error · **3** failed **and** the rollback
is unhealthy — treat as SEV-1 and page the on-call engineer.

## Rollback { #rollback }

| Situation | What to do | Time |
|---|---|---|
| Health gate fails during the deploy | Nothing: `deploy.sh` switches back to the previous tag and re-checks health (exit 1) | automatic, ~2 min |
| A problem found after a successful deploy | Actions → *Deploy production* → *Run workflow* with the **previous tag**; approve | < 15 min |
| Exit code 3 (rollback unhealthy) | SEV-1: [incident response](incident-response.md); check the database first (migration lock? disk full?), then the previous images | — |
| Bad data written by the release | Do not roll the database back. Fix forward with a data migration or a script reviewed by a second engineer; restore only if data is lost — [Backups and restore](backup-restore.md) | — |

!!! warning "Migrations are never reversed by a rollback"
    Rolling back switches the **code** to the previous images; the database keeps the new
    schema. That is safe only because every migration is backward compatible (below).

## Migration rules (expand / contract) { #migrations }

Every migration must work with **both** the previous release and the new one:

| Change | Release N (expand) | Release N+1 (contract) |
|---|---|---|
| Add a column | Add it nullable or with a database default | Make it required once every row has a value |
| Rename a column | Add the new column, write both, backfill | Read the new one; drop the old one a release later |
| Remove a column | Stop reading it (code only) | Drop it |
| Add a constraint | Add it `NOT VALID`, fix rows | `VALIDATE CONSTRAINT` |
| Big table change | Add the index `CONCURRENTLY` in its own non-atomic migration | — |

CI enforces this with `django-migration-linter` and `makemigrations --check`. Long data
backfills run as a background job, not inside the migration. Before a release with a migration
on a large table (journal lines, audit events), time it on a staging copy; the migrate step
times out after 15 minutes (`MIGRATE_TIMEOUT`) and then nothing is switched.

Partitioned tables (audit events by month, journal lines by organisation hash): partitions are
created three months ahead by a job; an alarm fires before they run out
([ADR-0005](../adr/0005-partitioning-strategy.md)).

## Hotfix { #hotfix }

Branch from the tag (`hotfix/<ID>-…`), fix with a test, merge to `main` through a pull request,
tag `v1.2.4`. Never deploy a commit that is not on `main`.
