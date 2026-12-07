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
