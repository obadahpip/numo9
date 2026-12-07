# Scale target proof (S-05-T10 … T13)

The S-06 scale target, proved before go-live: **500 organisations × 100,000 journal lines**
with report runs **p95 < 3 s**, the practice directory over 2,000 organisations **< 300 ms**
and dashboards **< 1.5 s**. The production-sized run needs a staging-sized database
(T-05-T03); the tools are in the repository.

## Fixture generator (S-05-T10)

```bash
NUMO9_ALLOW_FIXTURES=1 python manage.py make_scale_practice --orgs 500 --lines 100000 \
    --documents 2000 --bank-lines 5000 --contacts 50 --scratch [--distribution realistic] \
    [--password …]   # make scale-fixture
```

Per organisation (`numo9.scale.fixtures.make_scale_practice`): the fixture chart, the Canadian
tax table, a **province** (ON 40 %, QC 22 %, BC 14 %, AB 12 %, MB / SK / NS 3 %, NB 2 %, NL 1 %),
`--lines` posted, balanced, gap-free journal lines over the last year carrying the province's
**tax codes** (purchase side on debits, sales side on credits: standard ≈ 70 %, zero-rated /
exempt ≈ 15 %, none ≈ 15 %), a chequing account with `--bank-lines` **statement lines** (≈ 35 %
deposits; ≈ 40 % matched, 5 % ignored, the rest uncoded), `--documents` **documents** (PDF and
image metadata, ≈ 80 % archived) and contacts. `--distribution realistic` makes a quarter of the
organisations full size, half 20–60 % and a quarter 5–20 %; the default `flat` puts every
organisation at `--lines` (the target). Deterministic by `--seed`; scratch / staging only.

At full size this is 50 million journal lines, 2.5 million statement lines and 1 million
documents: run it on the staging-sized server, not on a laptop.

## k6 scale scenarios (S-05-T11)

In `tests/perf/` (shared helpers `tests/perf/lib/scale.js`; every script signs in as the scale
practice's admin, `EMAIL` / `PASSWORD`):

| Script | Load | Thresholds |
|---|---|---|
| `scale-reports.js` | 12-month P&L, balance sheet and trial balance as at today on a random organisation of a 50-organisation sample (`SAMPLE`), 20 users | report p95 < 3 s (each report too), no failed request |
| `scale-directory.js` | practice directory over 2,000 organisations: full list, first page + facets, word and Business Number searches, filters and sorts | p95 < 300 ms |
| `scale-dashboard.js` | practice home (`scope=all/mine`) and organisation home (layout + all widgets in parallel) on sampled organisations | p95 < 1.5 s (practice dashboard, organisation page load) |
| `scale-concurrency.js` | **50 concurrent users per organisation** (`USERS`) on 5 sampled organisations (`ORGS`): dashboard, journal and invoice lists, 12-month P&L, trial balance; think 4–6 s keeps each organisation near its 600/min rate limit | report < 3 s, dashboard < 1.5 s, lists < 1 s, no 5xx; `rate_limited` reported |

`tests/perf/run-scale.sh [OUT_DIR]` runs all four and keeps k6's JSON summaries
(`--summary-export`) for the nightly trend (S-05-T13). `make perf-scale` does the same.

**Read replica:** the scenarios assume reports read the replica (`DATABASE_REPLICA_URL`,
`numo9.replica.using_replica`, S-06-T10). Finding while writing them: the report engine
(`numo9.reports`) doesn't yet wrap its runs in `using_replica()`, so reports still read the
primary — first item of the S-05-T12 tuning loop.

## Nightly scale job and trend (S-05-T13)

`.github/workflows/scale-nightly.yml` (03:17 UTC nightly, or by hand): runs
`tests/perf/run-scale.sh` against the staging-sized server (environment `scale`: variable
`SCALE_BASE_URL`, secret `SCALE_PASSWORD`), then `tools/perf/scale_trend.py` adds tonight's p95s
(reports, directory, practice dashboard, organisation home, reports with 50 users per
organisation) to `scale-history.json` on the `perf-history` branch (last 120 nights), draws
`scale-trend.svg` (one line per measure, its target dashed) and posts a summary table — tonight,
target, met / missed, change since the previous night — on the run page. The results and chart
are kept 90 days as an artifact. The job fails when a k6 threshold was missed, after the trend is
recorded.

Until the staging-sized server exists (ADR-0002: bought at deployment) the job stops at its first
step with "SCALE_BASE_URL / SCALE_PASSWORD not configured".
