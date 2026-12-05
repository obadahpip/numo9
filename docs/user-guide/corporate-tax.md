# Corporate tax computation — accountant guide

The **corporate tax computation** works out a corporation's federal and provincial income tax for
a tax year from the **tax book**, step by step, and — once you, the accountant, confirm it —
posts the provision for income taxes to the accounting book. Open it from **Tax → Corporate tax**
(`/o/<org>/tax/corporate/<tax year>`). Like every tax-book screen it carries the **Tax book**
label and the tax-book border.

!!! warning "Software, not tax advice"
    Numo9 supplies accounting software; it does not give tax advice. Until an accountant confirms
    it, every computation is labelled **Estimate for accountant review** and must not be filed or
    relied on as a return. Confirming asks you to tick that you reviewed the computation and its
    inputs; your name, the time, the version and the attestation are kept in the audit log.

The computation is part of the **Tax** product (features `tax.corporate.read` / `.write`). You
need **See the corporate tax computation…** (`tax.corporate.view`) to open it, **Compute the
corporate tax…** (`tax.corporate.prepare`) to compute and change its inputs, and **Confirm the
corporate tax computation as the accountant…** (`tax.corporate.confirm`: practice admins,
accountants, owners, admins and accountant delegates) to confirm. Reviewers and read-only staff
see it.

## Terms (English / French)

| Term | French | What it is |
|---|---|---|
| Net income for tax | Revenu net aux fins de l'impôt | Accounting net income adjusted by Schedule 1 |
| Taxable income | Revenu imposable | Net income for tax less the non-capital losses applied |
| Canadian-controlled private corporation (CCPC) | Société privée sous contrôle canadien (SPCC) | Only a CCPC claims the small business deduction |
| Small business deduction (SBD) | Déduction accordée aux petites entreprises (DPE) | The lower rate on active business income up to the business limit |
| Business limit | Plafond des affaires | $500,000 federally (some provinces more), shared by associated corporations |
| Permanent establishment | Établissement stable | Where the corporation does business; taxable income is allocated among these provinces |
| Instalments | Acomptes provisionnels | Payments toward the year's tax, monthly or quarterly |
| Provision for income taxes | Provision pour impôts sur le revenu | The income tax expense booked in the accounting book |

## The eight steps

Each step is a line of the **waterfall**; open it to see its detail and its **source**.

1. **Accounting net income** — the accounting book's profit and loss for the tax year (link:
   Profit and loss). The computation's own provision journals are left out, so step 1 is net
   income *before* this provision.
2. **Schedule 1 adjustments by category** — the book-tax differences of the year grouped by their
   Schedule 1 category (amortization add-back line 104, meals and entertainment 121, CCA 403…),
   each with the journals behind it (link: Schedule 1 reconciliation; see
   [How the two books work](how-the-two-books-work.md)). A CCA claim that isn't posted yet is
   deducted here and marked "Not posted yet" — post it from the [CCA schedule](cca-claim.md).
3. **Net income for tax** = 1 + additions − deductions.
4. **Non-capital loss applied** — losses carried forward from earlier years (the carry-forward
   table the CCA claim and this computation keep), applied **oldest first**. Leave *Loss to apply*
   empty for the most that can be applied; type a smaller amount to keep losses for later. You
   can never apply more than the losses available or net income for tax. Losses older than 20
   years have expired and are listed but not applied. **Taxable income** = 3 − 4.
5. **Federal tax** — a CCPC's taxable income up to the business limit at the small business rate
   (9 % in 2026), the rest at the general rate (15 %). The business limit is the data limit ×
   your share of the associated group's limit × (1 − the reduction you entered for taxable capital
   or passive income) × days / 365 in a short tax year.
6. **Provincial tax** — taxable income allocated to each province of permanent establishment by
   its allocation %; in each province the small business part uses **that province's** limit
   (e.g. Saskatchewan and Prince Edward Island 600,000, Nova Scotia 700,000). A rate that changes
   inside the year is pro-rated by days and said in words (Ontario 3.2 % to 30 June 2026, 2.2 %
   from 1 July 2026).
7. **Total tax, instalments paid and balance** — balance = total − instalments and credits paid;
   negative is a refund. The balance is due 2 months after the year end, 3 months for a CCPC that
   claimed the small business deduction with taxable income within the limit.
8. **Next-year instalments** — none when the total tax is $3,000 or less; quarterly for a small
   CCPC (check taxable capital and the compliance history yourself), otherwise monthly; each is
   this year's total ÷ 4 or ÷ 12.

## Inputs

The few manual inputs are the **chips** above the waterfall:

- **CCPC**, **business limit share**, **limit reduction** and the **provinces of permanent
  establishment** with their allocation % (must total 100 %; without any, 100 % goes to the
  organisation's province) — the tax profile, saved for the organisation; the associated group
  note records how the limit is shared;
- **Instalments paid** — entered by hand until tax payments (G-09) feed them;
- **Loss to apply** — typed in place for the year.

Saving any of them recomputes.

## Versions, out of date and the diff

Every recompute that changes anything is a new **version**; versions are kept. When journals are
posted or reversed, the CCA claim is saved, posted or reopened, or an input changes after the
version shown, the screen says **Out of date** with the reason — recompute before confirming.
**Versions** lists them and shows **what changed** between a version and the last confirmed one:
only the figures that changed, old → new, and the inputs that changed.

## Confirming and the provision journal

**Confirm…** shows exactly the journal that will be posted: **Dr Income taxes – current** (with
Schedule 1 category *Provision for income taxes*, line 101) / **Cr Income taxes payable**, in the
**accounting book only**, dated the tax year end — the tax book is unchanged. The first
confirmation posts the total tax; a **reconfirmation posts only the difference** from the last
confirmed version (a decrease reverses the sides; no difference posts nothing). Confirming also
records the losses applied on the carry-forward table — a loss year adds its loss there — and
the version becomes **immutable**. It is refused while the general ledger is locked on the year
end (the message names the lock) and while the computation is out of date. Choose other provision
accounts in the tax profile when your chart doesn't use 7000 / 2150.

## Rates

Rates and business limits are **data with effective dates**, never code: **Tax → Corporate tax →
Rates** lists every row with its source and whether the client confirmed it. The seeded rows come
from the published 2026 tables and are marked **client to confirm**; uncertain values (for
example Newfoundland and Labrador's 2026 small business rate, where published tables disagree)
say so in their note. A change is a new row; a rate effective next year never changes this
year's computation. Accountants can **propose an override**; the platform owner accepts (the row
is added) or rejects it with a reason.

## Not included

Refundable taxes on investment income (Part I refundable portion, Part IV), the general rate
income pool and dividend refunds, tax credits (SR&ED, provincial credits), minimum taxes, capital
taxes, the Quebec 5,500-hour test, the manufacturing and processing deduction, other provincial
surtaxes, and figures the books don't hold (associated corporations' income, taxable capital).
Work these outside Numo9 and reflect them in the inputs or adjustments.
