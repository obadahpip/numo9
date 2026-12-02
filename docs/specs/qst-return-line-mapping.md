# QST return — line mapping (G-04-T01)

Status: **draft for sign-off by the client's accountant — the edition is not confirmed.** The
QST worksheet (G-04) reads its lines from data, not code: `backend/numo9/tax/data/return_forms_ca.json`
holds each edition of each return form, stored as `ReturnForm` / `ReturnLine` rows
(`numo9.tax.return_forms`). The line calculators (G-04-T03) fill the `amount` lines named
below; `entry` lines are typed on the return; `total` lines are computed by their formula.

The return is Revenu Québec's **FPZ-500-V** — *Goods and Services Tax/Harmonized Sales Tax
(GST/HST) and Québec Sales Tax (QST) Return* — for one filing period of one **QST
registration** (`TaxRegistration.type = qst`), the periods coming from the filing-cycle engine
(G-03a) with the QST registration's own frequency (G-04-T02). Revenu Québec administers both
taxes for Quebec registrants on one form; Numo9 keeps them as two worksheets (the GST/HST part
is the GST34 mapping, `docs/specs/gst-hst-return-line-mapping.md`) because the two
registrations may file at different frequencies. Only the **QST part** is mapped here.

## 1. Assumption (to confirm)

- The client has not confirmed the edition. The line set below is recorded as the **current
  FPZ-500-V**, effective from **2013-01-01** (QST harmonisation: the QST no longer applies on
  the GST, and the form's QST part has kept this structure since), open-ended, `confirmed: false`.
- The QST lines mirror the GST/HST lines of the same form (2xx for 1xx: 203 ↔ 103 … 215 ↔ 115).
  Lines 203, 204, 206 and 207 are the detail lines of the online return (Clic Revenu / the
  software-filing format); the paper form shows their totals 205 and 208.
- Line 101 (total supplies) is shared by both parts of the form; on the QST worksheet it is the
  supplies made in Quebec subject to QST (taxable and zero-rated). Implemented (G-04-T03) as the
  net amount of sales lines that carry QST under a taxable code, or whose code is zero-rated;
  an Ontario HST sale, a GST-only line and an exempt sale are not on it.

**Confirming or changing the edition is a data change**, never code:

- *Same lines, confirmed* — set `"confirmed": true` on the FPZ-500 entry. From then on its lines
  are frozen (filed returns use them).
- *Corrections before sign-off* — edit the lines of the unconfirmed entry; the next `migrate`
  (or `manage.py seed_return_forms`) replaces them.
- *Another edition* — end the current entry (`"effective_to": "<day before>"`) and add a new
  entry with its `edition`, `effective_from` and lines. A period uses the edition in force on its
  last day (`return_forms.form_for_period`). Editions of a form may not overlap (database
  constraint `tax_returnform_no_overlap`); a file with an unknown line reference, a formula cycle
  or a missing calculator is refused (`validate_form`).

## 2. Lines of the QST part

| Line | Revenu Québec label (EN / FR) | Kind | Calculator / formula | Lists documents |
|---|---|---|---|---|
| 101 | Total supplies / Total des fournitures | amount | `qst.supplies` | yes |
| 203 | QST collected or collectible / TVQ perçue ou à percevoir | amount | `qst.collected` — Σ QST on sales by tax point in the period, credit notes negative | yes |
| 204 | Adjustments to be added to the net QST / Redressements à ajouter à la TVQ nette | amount + entry | `qst.adjustments_added` — late-adjustment increases (G-03-T08 reuse) + amount typed on the return (e.g. bad debt recovered, ITR recapture) | yes |
| 205 | Total QST and adjustments / Total de la TVQ et des redressements | total | `{203} + {204}` | — |
| 206 | Input tax refunds (ITRs) / Remboursements de la taxe sur les intrants (RTI) | amount | `qst.itr` — Σ claimable QST of purchases (partial % rules of G-01) | yes |
| 207 | Adjustments to be deducted / Redressements à déduire | amount + entry | `qst.adjustments_deducted` — late-adjustment decreases + amount typed (e.g. bad debts written off) | yes |
| 208 | Total ITRs and adjustments / Total des RTI et des redressements | total | `{206} + {207}` | — |
| 209 | Net QST / Taxe nette (TVQ) | total | `{205} - {208}` (negative: refund position) | — |
| 210 | Instalments / Acomptes provisionnels | entry | typed (annual filers; G-09 later) | — |
| 211 | Rebates / Remboursements | entry | typed | — |
| 212 | Total other credits / Total des autres crédits | total | `{210} + {211}` | — |
| 213 | Balance (line 209 minus line 212) / Solde | total | `{209} - {212}` | — |
| 214 | Refund claimed / Remboursement demandé | total | `max(0, -{213})` | — |
| 215 | Payment / Paiement | total | `max(0, {213})` | — |

GST, HST and PST never feed the QST lines; QST never feeds the GST34. The GST34 is recorded in
the same file (edition GST34-2, unconfirmed like its mapping) so both returns follow one
pattern; its formulas reproduce G-03's calculator (`tests/test_tax_return_forms.py`).

## 3. Formula language

`{line}` references, `+ - *`, parentheses, decimal numbers, `max(a, b, …)`, `min(a, b, …)`.
Parsed by a small parser (no `eval`); results are rounded to cents.

## 4. Worked example

Monthly QST filer, June 2026: sales 10,000.00 + QST 997.50; a late increase 19.95; purchases
with QST 399.00; a bad debt 9.98; instalment 100.00 →
203 = 997.50 · 204 = 19.95 · 205 = 1,017.45 · 206 = 399.00 · 207 = 9.98 · 208 = 408.98 ·
209 = 608.47 · 210 = 100.00 · 212 = 100.00 · 213 = 508.47 · 214 = 0.00 · **215 = 508.47**.

## Sign-off

| Role | Name | Date | Edition confirmed |
|---|---|---|---|
| Client's accountant | | | |
| Product owner | | | |
