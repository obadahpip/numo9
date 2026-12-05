# ADR-0015: Payroll constants as versioned data — CRA editions uploaded, validated, effective-dated and immutable

| | |
|---|---|
| **Status** | proposed — becomes accepted when the N-12 pull request is merged |
| **Date** | 2026-12-05 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR); client confirms the figures (Agreement 9.1(c), 15.1) |
| **Deliverable / task** | N-12-T17 (the phase plan calls it "ADR-005"; repository numbering is sequential and ADR-0005 is already the partitioning decision, so it is ADR-0015). Used by N-01 (constants by tax year), N-04 (statutory calculations), N-08 (slips), N-13 (vacation / statutory holiday pay). |

## Context and problem statement

Canadian payroll depends on figures that change at least once a year and sometimes mid-year: CPP,
CPP2, EI, QPP, QPP2 and QPIP rates and maxima, federal and provincial tax brackets, constants and
credits (CRA T4127, Revenu Québec TP-1015.F), claim codes. The phase plan (§0, §1.4) says these are
**data, never code**: loaded from the CRA editions the client uploads or confirms. Payroll must
also be reproducible — a pay run posted in March must keep the figures it was computed with even
after a July edition arrives, and a correction must never silently rewrite posted pay. This ADR
fixes how editions are stored, checked, activated and selected before any calculation (N-04)
reads them.

## Decision drivers

1. **No magic numbers** — no statutory rate, threshold or maximum in Python (semgrep rule of
   phase plan §8); one place to change them.
2. **Reproducible and auditable** — what figures a run used is knowable forever; editions are
   never edited after activation; every upload and activation is in the platform audit log.
3. **Mid-year changes** — the July T4127 edition applies from its date; a pay date selects the
   edition in force on that date (tax year = pay date year).
4. **Wrong data is caught before it pays anyone** — row-level parse errors, semantic checks
   (maxima = rate × earnings, brackets contiguous), a diff against the edition in force, and two
   people (uploader ≠ activator).
5. **Simple for the Platform Owner** — one template, three formats (XLSX, CSV, JSON).

## Considered options

1. **Constants in code** (a Python module per tax year).
2. **Key-value settings rows** edited one by one in an admin screen, effective-dated per value.
3. **Versioned editions**: one uploaded file per publication → an immutable `PayrollEdition` with
   typed child tables, a status machine and effective-dated activation.

## Decision outcome

**Chosen option:** "Versioned editions" (3), because it meets all five drivers: figures are data
(1), an edition is frozen from validation and stamped on runs (2), effective dates select the
edition per pay date (3), the upload pipeline validates and diffs a whole publication at once
(4), and the template mirrors how the CRA publishes (5).

The model:

- **`PayrollEdition`** (platform data, `PlatformAudited`): tax year, name ("T4127 July 2026"),
  `effective_from`, `effective_until` (exclusive), status, source file name/format, SHA-256
  checksum (unique — the same file can't be uploaded twice), the parsed payload, metadata
  (source, "as confirmed by client/CRA T4127", `confirmed`), validation report, uploader,
  activator.
- **Child tables** keyed by edition: `FederalBracket` (R, K), `ProvincialBracket` (V, KP),
  `ProvincialConstant`, `StatutoryConstant` (CPP/CPP2/EI/EI_QC/QPP/QPP2/QPIP), `ClaimCode`,
  `MiscConstant`. Amounts `Decimal(14,2)`, rates `Decimal(9,6)` fractions — never floats.
- **One edition covers FED + all 13 provinces and territories** (Quebec's provincial tax from
  TP-1015.F in the same file). An incomplete edition fails validation. A future per-jurisdiction
  edition (e.g. a Revenu Québec-only update) would add a jurisdiction set; the resolver already
  takes the jurisdiction.
- **Status machine**: `draft → validated → active → superseded`; `validated → draft` (reopen).
  Figures are written only in draft (model and queryset guards); active and superseded editions
  never change except the activation bookkeeping; only drafts can be deleted (cascading to their
  figures).
- **Activation** (`activate_edition`): the edition in force on the chosen date is superseded from
  that date and keeps the earlier pay dates; an edition for the same date is fully replaced (empty
  period); an edition already in force later caps the new one. Exactly one edition is in force on
  any day — also a PostgreSQL GiST exclusion constraint on `daterange(effective_from,
  effective_until, '[)')`. The uploader can't activate (two-person rule); the system
  (`load_payroll_edition`) can.
- **Resolver** `edition_for(jurisdiction, pay_date)`: the edition in force on the pay date, cached
  with a version counter bumped on every edition change (the ADR-0004 pattern).
- **Runs** (N-01-T04, N-02) store a snapshot of the edition ids and constants they used; switching
  edition recomputes **draft** runs only (N-12-T10); posted runs show "computed with edition X".

### Consequences

- Good: a CRA publication is reviewed and activated as a unit, with a diff; past pay is
  reproducible; payroll code reads `PayrollConstants` (N-01), never literals.
- Good: the database itself refuses two editions in force on one day.
- Bad: a one-figure correction needs a new upload (new checksum) — intentional: the corrected
  edition is reviewed, diffed and audited like any other.
- Bad: the seeded 2026 editions (N-12-T12) are **unconfirmed** — several provinces carry 2025
  figures forward. Mitigation: every row and the metadata are flagged, `confirmed: no`, and the
  client confirms or replaces them before production use (Agreement 9.1(c)).
- Bad: one edition must hold all 14 jurisdictions, so a province-only change is re-published as
  a whole edition (the diff shows only that province's changes).

### Confirmation

- Tests: `tests/test_payroll_edition_*.py` (status machine, frozen figures, parser, validators,
  duplicate guard, diff, activation incl. a Hypothesis property test that no two editions are in
  force on one day, resolver), `tests/test_payroll_seed_editions.py` (Plan §1.7 constants).
- Database: `payroll_edition_no_overlap` exclusion constraint; checksum unique.
- Review: phase plan §8 semgrep rule (no numeric literals like `0.0595` in `payroll/`).

## Pros and cons of the options

### Constants in code

- Good, because it is the least work today.
- Bad, because every rate change is a deployment, the client can't confirm figures without a
  developer, and the history of what applied when lives in git rather than the data (drivers 1–3).

### Key-value settings rows

- Good, because single values are easy to edit.
- Bad, because a publication is checked value by value: no whole-edition validation, no diff, easy
  to activate half an update; per-value effective dates make "what did March use?" a query over
  hundreds of rows (drivers 2, 4).

### Versioned editions

- Good, because of drivers 1–5 above.
- Bad, because of the upload-per-correction and whole-edition constraints (consequences above).

## More information

- Template: [Payroll edition template](../payroll/edition-template.md).
- Phase plan: Phase 3 §6 N-12, N-01; risks register ("wrong data uploaded").
- Follow-ups: N-12-T10 (draft-run recompute on activation), T13–T15 (platform API and console
  UI), T16 (edition-switch acceptance fixture), N-01-T04 (run snapshot).
- Revisit when Revenu Québec or the CRA publish in a form that suits per-jurisdiction editions, or
  when an organisation-level override is needed (Platform Owner only, phase plan N-12).
