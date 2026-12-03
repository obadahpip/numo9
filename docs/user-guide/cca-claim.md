# The CCA schedule and claim (tax book)

The **CCA schedule** is Numo9's Schedule 8: for each tax year, every capital cost allowance (CCA)
class with its undepreciated capital cost (UCC), the most CCA you may claim, and the **claim you
choose** — anywhere from 0 to the maximum, including the full maximum even when it creates or
increases a loss. The claim posts to the **tax book only**; the accounting book (and its book
amortization from the depreciation runs) never changes. Open it from **Tax → CCA schedule**
(`/o/<org>/tax/cca/<tax year>`). Every CCA screen carries the **Tax book** label and the tax-book
border so it is never mistaken for the accounting book.

The CCA schedule is part of the **Tax** product. You need **See the CCA schedule…**
(`tax.cca.view`) to open it and **Choose CCA claims, post them to the tax book and reopen them**
(`tax.cca.claim`: practice admins, accountants, owners, admins and accountant delegates) to change,
post or reopen a claim. Reviewers and read-only staff see the schedule and the export.

## Terms (English / French)

| Term | French | What it is |
|---|---|---|
| Capital cost allowance (CCA) | Déduction pour amortissement (DPA) | The tax deduction for depreciable property, by class; the tax counterpart of book amortization |
| Undepreciated capital cost (UCC) | Fraction non amortie du coût en capital (FNACC) | A class's balance for tax: opening UCC + additions − dispositions − CCA claimed |
| Half-year rule | Règle de la demi-année | Only half of the year's net additions earn CCA in their first year |
| Accelerated Investment Incentive (AII) | Incitatif à l'investissement accéléré (ACCII) | A larger first-year CCA on eligible additions, set by date in Numo9's data |
| Recapture | Récupération | Income when a class's UCC is below zero at the year end |
| Terminal loss | Perte finale | A deduction when a class has no property left but UCC remains |
| Non-capital loss | Perte autre qu'une perte en capital | A negative net income for tax, carried forward to later years |

## The tax year

Tax years are named by the calendar year they **end** in: with a 31 March year end, "2026" runs
1 April 2025 – 31 March 2026. A corporation's **short first year** (incorporated on 1 July, year
end 31 December) is 184 days: the screen says so and the maximum CCA is pro-rated by 184/365.
Use **Previous tax year** / **Next tax year** to move between years. A year's opening UCC is the
previous year's closing UCC; for the first year Numo9 keeps, the opening UCC is entered at
conversion and stays as entered.

## Choosing the claim

The grid lists each class: opening UCC, additions, dispositions (the lesser of the proceeds and
the capital cost), the half-year / AII adjustment, the rate, the **maximum CCA**, the **Claim**
and the closing UCC, with a totals row and the year's recapture and terminal loss under it. Only
**Claim** can be changed. Type any amount from 0 to the class's maximum (1,000, 1 000,00 and
$1,000.00 are all read), or use the buttons on the row:

- **0** — claim nothing for the class this year (its UCC stays for later years);
- **Optimal** — claim just enough to bring net income for tax to 0, taking what the other classes'
  claims leave;
- **Max** — claim the class's maximum.

**Apply optimal to all classes** (in the panel) fills every class in the grid's order. **Save
claims** keeps your choice. If a colleague saved the same year after you opened it, Numo9 says who
and asks you to **Reload** — nothing of theirs is overwritten.

## The effect on net income for tax

The panel beside the grid follows every keystroke:

- **Net income before CCA** — revenue less expenses of the tax year in the tax book (book
  amortization taken out, since CCA replaces it);
- **CCA claimed** and **Net income after CCA**;
- **Non-capital loss created** (the year had no loss) or **Loss increased by** (it already had
  one), and the **Loss carried forward**;
- **CCA left in the pools** — the part of the maximum not claimed, which stays in UCC for later
  years.

The switch **Claim maximum even if it creates or increases a loss** sets every claim to its
maximum (switching it off brings back what you had typed). The sentence under it says what that
means in words, for example:

> Creates a non-capital loss of 1,300.00 carried forward.

**Worked example.** Net income for tax before CCA is 500.00. Class 8 got a 10,000.00 desk this year
(half-year rule: 5,000.00 × 20 % = 1,000.00 maximum) and Class 10 has 2,666.67 of opening UCC
(× 30 % = 800.00): the maximum is 1,800.00.

- Claim the maximum: net income for tax is (1,300.00) and a **1,300.00 non-capital loss** is
  carried forward.
- Claim the optimal 500.00: net income for tax is 0.00, there is no loss, and 1,300.00 more UCC
  stays in the pools for next year.

Either way the accounting book is exactly the same.

## Posting and reopening

**Post claim…** shows the journal before it posts: one **tax-adjustment** journal dated the tax
year end, every line in the tax book — Dr *Capital cost allowance (tax book)* / Cr *Accumulated
CCA (tax book)* for each class's claim, and, if book amortization was posted to both books for the
year, the lines that take it out of the tax book. It also says **Accounting book unchanged**.
Posting records the year's loss carry-forward and makes the claims read-only. It is refused while
the tax year end is on or before the **Sales tax** or **GL lock date**, and the message names the
lock ("Sales tax locked to 31 Dec 2026: …").

**Reopen…** (a reason of 10 characters at least, kept in the audit log) reverses the journal —
never edits or deletes it — removes the loss carry-forward and makes the claims editable again;
post again when you are done. The corporate tax computation (G-08) is marked **out of date**
whenever a claim is saved, posted or reopened, until it is recomputed.

## Exporting Schedule 8

**Export PDF** and **Export XLSX** download the schedule of the year — the same classes and
totals as the screen (the XLSX totals are formulas). The same figures feed the T2 Schedule 8
(G-07) and the corporate tax computation (G-08).

## What is calculated for you, and when

Every figure of an open year is worked out from the **asset register** each time the schedule
opens (and again when an asset is disposed of):

- **Additions** — the capital cost of every registered asset that became available for use in
  the tax year (in-service date), up to the class's prescribed limit (Class 10.1, 54).
- **Dispositions** — for every posted disposal of the year, the lesser of the proceeds and the
  capital cost of the part disposed ("Dispose…" on the asset); a reversed disposal no
  longer counts.
- **Half-year rule** — the base is reduced by half of the additions subject to the rule less the
  dispositions (classes exempt from the rule, such as Class 12, and assets with the rule turned
  off are left out).
- **Accelerated Investment Incentive and immediate expensing** — from dated data: AII property
  available for use from 21 November 2018 to 2023 adds half of its net addition instead
  (factor 1.5), from 2024 to 2027 it is not halved (factor 1.0); designated immediate expensing
  property (2021–2023) is deducted in full up to the year's limit.
- **Maximum CCA** — rate × (UCC before CCA + adjustment), pro-rated by days/365 in a short year;
  straight-line classes (Class 13) over each improvement's term, kept between 5 and 40 years,
  half in the first year.
- **Recapture and terminal loss** — a negative UCC is recaptured, a class left with UCC and no
  property has a terminal loss; either way the class claims nothing and closes at 0.00.
- **Closing UCC** — UCC before CCA − the claim: a claim below the maximum leaves the unclaimed
  CCA in the UCC for next year (claim 500.00 of 1,800.00 → 1,300.00 more UCC).

A claim set to "Claim maximum even if it creates or increases a loss" claims every class's
maximum. A posted year is not recalculated: reopen it to bring in later changes. Figures entered
at conversion (a filed Schedule 8 brought in as it was) are kept as entered.
