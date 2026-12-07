# ADR-0008: Two books from one ledger — book semantics, retained earnings per book, immutability

| | |
|---|---|
| **Status** | accepted (2026-11-30, on merge of the K-07 pull request #209) |
| **Date** | 2026-11-30 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | K-07-T01 (the phase plan calls it "ADR-004"; repository numbering is sequential, so it is ADR-0008) |

## Context and problem statement

ADR-0003 gave every journal line a `book` — `both`, `accounting` or `tax` — and made each entry
balance in every book it touches. Until K-07 the reports (K-01/K-02) read the accounting book and
only offered the tax book as a parameter; nothing said **who** may post to the tax book, how a
book-tax difference is classified, how each book closes its year, how the conversion opens the tax
book, or how anyone proves the two books still reconcile. Canadian corporations file a T2 whose
Schedule 1 reconciles accounting net income to net income for tax purposes; Numo9 must produce that
reconciliation from the ledger, to the cent, every time (phase plan §6.8 K-07 card; Project Plan
v2 component K; xero_teardown — Xero has a single book and no tax book at all).

## Decision drivers

1. **One ledger, two views** — no second set of entries that can drift; the tax book is the
   accounting book plus explained differences.
2. **Every difference is explained** — a line that exists in one book only says why (a Schedule 1
   category) and which journal caused it.
3. **Each book balances on its own** — TB(accounting) = 0 and TB(tax) = 0 for any set of postings.
4. **Source documents never touch the tax book alone** — an invoice, bill, payment or bank
   transaction is the same fact in both books.
5. **Immutability** — the book of a posted line never changes (ADR-0003 §3); corrections reverse.
6. **Provable** — a release gate recomputes the reconciliation on every fixture and fails on drift.

## Considered options

1. **Book dimension on lines (ADR-0003) + rules on who posts which book + a category per
   difference** — chosen.
2. A separate tax ledger (copy of every entry, edited for tax).
3. Tax adjustments kept outside the ledger (a worksheet applied at report time).

## Decision outcome

**Chosen option 1.** It keeps ADR-0003's single append-only ledger; the two books are queries.

### 1. Book semantics

| Line `book` | Accounting book | Tax book | Who may post it |
|---|---|---|---|
| `both` | ✓ | ✓ | every posting (the default) |
| `accounting` | ✓ | — | any journal (e.g. book amortization the tax book replaces by CCA, accounting-only reserves) |
| `tax` | — | ✓ | **only** journal type *Tax adjustment* (C-03), the system types *Closing* and *Depreciation*, opening balances (C-05 conversion, journal type `opening`), and the system processes `year_end`, `conversion`, `recode` (a re-post keeps its books), `cca` (I-03) and `corporate_tax` (G-08) |

- **Accounting book** = lines with `book ∈ {both, accounting}`; **tax book** = lines with
  `book ∈ {both, tax}` — one filter, `numo9.ledger.balances.line_books(book)`, used by every query
  (K-07-T05: the book-aware query layer replaces the direct filters of K-01/K-02).
- The database keeps `book ∈ {accounting, tax, both}` (check constraints since C-02); the
  posting rules refuse a `tax` line on any other journal (`ledger.journal.tax_book_type`,
  K-07-T03), e.g. an invoice line with `book = tax`.
- A tax-adjustment journal is all `tax` lines (C-03-T03) and each of its lines on a revenue or
  expense account carries a **tax adjustment category** — the Schedule 1 line it explains
  (`TaxAdjustmentCategory`, seeded: amortization add-back, CCA deduction, 50 % meals and
  entertainment, fines and penalties, non-deductible reserves, other additions, other deductions…;
  K-07-T04). An accounting-only line may carry one too (amortization is the add-back); without one
  it is reported as "Accounting-only entries (no category)".

### 2. Reconciliation identities (the contract the tests and the release gate check)

For any period, with P&L lines only (revenue and expense accounts), signed as net income:

```
tax NI = accounting NI − Σ(accounting-only P&L lines) + Σ(tax-only P&L lines)
```

and for every account, `tax balance = accounting balance − accounting-only + tax-only`. The **Book
Reconciliation** report lists exactly these columns by account with the journals that caused each
difference (K-07-T11); the **Schedule 1 reconciliation** groups the same differences by category
into additions and deductions (K-07-T12). Difference = 0.00 is a release gate (K-07-T20,
`manage.py tieout_books`) and an exceptions rule (K-07-T21).

### 3. Retained earnings per book

The year-end roll (C-06-T04) posts **one closing journal per book** (journal type Closing, caller
`year_end`): the accounting book's revenue and expense balances against Retained earnings with
`book = accounting` lines, the tax book's with `book = tax` lines. One Retained earnings account
therefore carries two balances — `retained_earnings(book, as_of)` in the query layer — and a
reopen reverses both journals. No second equity account is needed: the book filter separates them
(K-07-T06).

### 4. Opening balances per book

A conversion (C-05) enters the old system's trial balance once; K-07-T07 adds an optional **tax
column** per line. Empty means "same as accounting" and the line posts as `both`; a different tax
amount posts the accounting amount as an `accounting` line and the tax amount as a `tax` line. The
tax column must balance on its own (`conversion.tax_unbalanced`), so the tax book's opening TB is
zero like the accounting book's.

### 5. Immutability

A posted line's book is part of the posted row: the C-02 trigger refuses any UPDATE, and the Django
guard refuses it first. Find & recode (C-07) never changes a book: a batch asking for one is refused
(`ledger.recode.book_immutable`, K-07-T08); to move an amount between books, reverse the journal and post the
right one.

### 6. Reports

Every report endpoint takes `book = accounting | tax | side_by_side` (K-07-T14). Side by side
returns, for single-column statements (P&L, BS, TB), three columns per row — Accounting ·
Adjustments (tax − accounting) · Tax — computed from the same two runs, so each row reconciles by
construction. Cached results are keyed by organisation, report, parameters, **book** and the
organisation's **ledger version** (bumped by every posting), so switching book can never show the
other book's figures (K-07-T13). Tax-book screens carry a distinct accent border and a "Tax book"
label (K-07-T17).

### Consequences

- Good: one ledger; each book's TB is zero by construction; every book-tax difference is a visible,
  categorised, audited line with its journal; Schedule 1 comes straight from the ledger.
- Good: no rewrite of existing postings — ordinary documents stay `both`.
- Bad: every query must use the book filter. Mitigated by the single query layer (T05) and the
  property tests (T09/T10).
- Bad: older data posted `tax` lines through general journals before the rule existed (test
  fixtures only; there is no production data before go-live). The rule applies to new postings;
  the exceptions rule flags tax-only lines without a category.

### Confirmation

| Rule | Checked by |
|---|---|
| `tax` lines only on tax-adjustment / system postings | K-07-T03 unit tests |
| Category required on tax-adjustment P&L lines | K-07-T04 unit tests |
| Reports read books through one layer; existing report tests green | K-07-T05 regression |
| RE per book after the year-end roll | K-07-T06 |
| Tax-book opening TB balances | K-07-T07 integration |
| Book immutable on posted lines; recode refuses book changes | K-07-T08 |
| TB(accounting) = TB(tax) = 0; NI identity | K-07-T09/T10 Hypothesis, 1,000 examples |
| Reconciliation nets to 0 on every fixture | K-07-T11, T20 CI gate (fails on injected drift) |
| Cache never mixes books | K-07-T13 |

## Pros and cons of the options

### Option 1 — book dimension + rules + categories

- Good: single source of truth; cheap queries (index `(organisation, account, date, book)`).
- Good: the identities are checkable in SQL and in property tests.
- Bad: rules live in the posting policy, not the database (a line doesn't know its journal type) —
  mitigated by the one-way-in contract (only `numo9.ledger.services` writes lines).

### Option 2 — separate tax ledger

- Good: tax book can be anything.
- Bad: two copies of every entry drift; doubles storage and posting time; no proof of
  reconciliation.

### Option 3 — adjustments outside the ledger

- Good: simple to build.
- Bad: the tax book isn't a book (no TB, no drill-down, no audit trail, no year-end roll).

## More information

ADR-0003 (book dimension), phase plan §6.8 K-07 card, C-03 (tax-adjustment journals), C-05
(conversion), C-06 (year end), C-07 (recode), K-09 (exceptions). Revisit when G-08 (corporate tax
computation) posts system tax lines.

## Go-live review (T-04-T05, 2026-12-07)

Phase 5 plan "ADR-004 Two-book model". Status moved from *proposed* to *accepted*: the rule of
this repository is that an ADR is accepted when its pull request is merged, and K-07 was merged
on 2026-11-30 (#209). Re-confirmed for release `v1.0.0`:

| Part | Implemented by |
|---|---|
| Book dimension on every line (`both` / `accounting` / `tax`), one filter for every query | ADR-0003, `numo9.ledger.balances.line_books` |
| Tax-adjustment journals: `tax` lines with a Schedule 1 category; who may post the tax book | C-03-T03, K-07-T03/T04 |
| Reconciliation identities and the Book Reconciliation / Schedule 1 reports | K-07-T11/T12; the books assurance rule (`numo9/assurance/rules/books.py`) |
| Retained earnings and opening balances per book | C-06 year end, C-05 conversion |
| System tax lines of the corporate tax computation (the "revisit" in More information) | G-08 (#266) posts through the same rules — no change to this decision |

Confirmation re-run for this review: `tests/test_two_book_properties.py` and
`tests/test_reports_book_reconciliation.py` pass. Accountant-facing explanation:
[How the two books work](../user-guide/how-the-two-books-work.md).

