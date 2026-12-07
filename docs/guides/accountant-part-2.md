# Accountant guide — part 2: tax, two books, operations, payroll and the close

Continues [part 1](accountant-part-1.md). Each section answers the questions accountants ask most
and links to the detailed user-guide page.

## 1. Sales tax { #tax }

### How does Numo9 choose the tax on a line? { #tax-engine }

Every line carries a **tax code** (for example *ON HST 13 %* or *QC GST 5 % + QST 9.975 %*).
Codes are effective-dated: a rate change takes effect on its date, and documents dated before it
keep the old rate. The **place of supply** — where the customer is, or where goods are delivered —
decides the province's code on sales; Numo9 suggests it from the contact's address and you can
change it on the document. Zero-rated and exempt supplies are separate codes, because they land on
different return lines.

### Returns, cycles and payments { #returns }

| Task | Guide |
|---|---|
| Prepare, review and file the GST/HST return (lines 101–115, drill-down to every amount) | [Preparing and filing your GST/HST return](../user-guide/gst-hst-return.md) |
| Prepare and file the QST return | [Preparing and filing your QST return](../user-guide/qst-return.md) |
| Change the filing frequency (monthly, quarterly, annual) or file an out-of-cycle period | [Changing your GST/HST filing frequency](../user-guide/changing-filing-frequency.md) |
| Stop filing (deregistration) and restart later | [Stopping and restarting GST/HST or QST filing](../user-guide/stopping-and-restarting-filing.md) |
| Pay the CRA or Revenu Québec from Numo9 | [Pay your taxes from Numo9](../user-guide/pay-your-taxes.md) |

The return workflow is **prepare → review → file**: the reviewer must be someone other than the
preparer, and filing needs the confirmation number the CRA or Revenu Québec gives. Filing moves
the sales-tax lock date to the period's end — a filed return never changes. An amendment creates
version 2 with a reason; the original stays viewable. A change dated in a filed period (for
example an invoice revision) goes into the next open period as a **late adjustment**.

!!! warning "Filing is final"
    Once filed, a return can only be amended, never edited. Check the drill-down and the
    tie-out to the ledger before you file.

**Tax payments.** The *Pay* button on a return, a remittance or an instalment prepares the
payment with the right program account and period. Depending on the organisation's route, the
money moves through a payment provider, a bank bill-payment file you upload to online banking,
or the **assisted route** (Numo9 pre-fills everything and opens the CRA or Revenu Québec page; you
record the payment) — the assisted route is always available.

## 2. Two books, CCA and corporate tax { #two-books }

### Why are there two books? { #books }

Every entry is in the **accounting book**, the **tax book**, or both (the default). The tax book
is the accounting book plus explained differences: amortization replaced by CCA, 50 % of meals
and entertainment, non-deductible items, reserves. Each difference has a Schedule 1 category, so
Numo9 produces the Schedule 1 reconciliation from the ledger to the cent. See
[How the two books work](../user-guide/how-the-two-books-work.md) and
[The adjusted trial balance](../user-guide/adjusted-trial-balance.md).

- Post book-tax differences with a journal of type **Tax adjustment** (tax-book lines only, each
  with its category). Invoices, bills and bank transactions are always in both books.
- The **Book reconciliation** report shows, per account, accounting balance, accounting-only,
  tax-only and tax balance, with the journals behind each difference. Its difference must be
  0.00 — an assurance rule checks it.

### Fixed assets and CCA { #cca }

1. Register assets in the [asset register](../user-guide/fixed-assets.md) (or let a bill coded to a
   fixed-asset account propose one); give each its book method and its **CCA class**.
2. Run **depreciation** monthly or yearly for the accounting book
   ([Depreciation runs](../user-guide/depreciation-runs.md)).
3. At the year end, prepare the **CCA schedule** (additions, disposals, half-year rule,
   accelerated investment incentive, recapture and terminal loss). Claim any amount up to the
   maximum — including the **full CCA claimed even when it creates or increases a loss** — and post
   the claim to the tax book: [The CCA schedule and claim](../user-guide/cca-claim.md).

### Corporate tax { #corporate-tax }

The corporate tax computation starts from accounting net income, applies the Schedule 1 additions
and deductions from the tax book, then the federal and provincial rates (small business
deduction and the business limit, province allocation), less instalments paid; it can post the
tax expense and payable. Versions are kept; a filed version is locked. See
[Corporate tax computation](../user-guide/corporate-tax.md),
[GIFI mapping and the T2 export](../user-guide/gifi-and-t2-export.md) and
[Statements for tax purposes](../user-guide/tax-statements.md).

## 3. Inventory and finance { #inventory-finance }

| Topic | Guide |
|---|---|
| Items, price lists, units of measure | [Items and price lists](../user-guide/items-and-price-lists.md), [Units of measure](../user-guide/units-of-measure.md) |
| Stock by location, transfers, stock takes, reorder points | [Locations and stock on hand](../user-guide/locations-and-stock-on-hand.md), [Reorder points and stock takes](../user-guide/reorder-and-stock-takes.md) |
| Costing (moving average or FIFO), landed cost | [Inventory costing](../user-guide/inventory-costing.md) |
| Batches, serial numbers, expiry; assemblies | [Batches and serial numbers](../user-guide/batches-and-serial-numbers.md), [Assemblies](../user-guide/assemblies-and-bills-of-materials.md) |
| **How much to order and when (EOQ)** | [EOQ](../user-guide/eoq.md) |
| **Which products make money; margins and price scenarios** | [Best sellers](../user-guide/which-products-make-money.md), [Margins and price scenarios](../user-guide/pricing.md) |
| Loans: schedules, payments, interest accruals | [Loans](../user-guide/loans.md), [Loan schedules](../user-guide/loan-schedules.md), [Loan postings](../user-guide/loan-postings.md) |
| Credit terms, late interest, finance KPIs | [Credit terms](../user-guide/credit-terms.md), [Finance reports](../user-guide/finance-reports.md) |

A loan has its own amortization schedule (rate, payment and compounding frequency); payments post
the principal and interest split automatically, and an extra payment or a rate change creates a
new schedule version while posted lines never change.

## 4. Payroll and HR { #payroll }

### Before the first pay run { #payroll-setup }

1. **CRA tables** — the payroll constants in force for the pay date must be loaded (the platform
   owner uploads each new edition; see [Payroll tables](../user-guide/payroll-constants.md)).
2. **Workers** — employees and contractors, with province of employment, TD1 claims and direct
   deposit details ([Employees and contractors](../user-guide/employees.md)). If unsure whether
   someone is an employee, use the [worker classification](../user-guide/worker-classification.md)
   questionnaire; its answers are kept as evidence.
3. **Pay schedules and pay items** — [Pay schedules and pay runs](../user-guide/pay-runs.md),
   [Earnings, deductions and benefits](../user-guide/pay-items.md).
4. **Year-to-date amounts** for workers who were paid earlier in the year in another system, so
   CPP, CPP2, EI and tax stop at the annual maximums.

### Running payroll { #pay-run }

**Draft → calculate → submit → approve → pay.** The approver can't be the preparer and needs a
pay-run limit that covers the total. After approval: the direct-deposit file
([CPA 005](../user-guide/direct-deposit-file.md)), pay stubs and the register
([Pay stubs and the payroll register](../user-guide/pay-stubs-and-register.md)), and the payroll
journal. Then the **source-deduction remittance** to the CRA by its due date
([Remittances](../user-guide/remittances.md)).

Also: [Records of Employment](../user-guide/roe.md),
[statutory holidays and vacation pay](../user-guide/statutory-holidays-and-vacation-pay.md),
[year-end slips (T4, T4A, T5, RL-1)](../user-guide/year-end-slips.md),
[leave policies](../user-guide/leave-policies.md),
[onboarding and offboarding](../user-guide/onboarding-and-offboarding.md),
[HR letters](../user-guide/hr-letters.md) and what employees see in
[self-service](../user-guide/employee-self-service.md).

## 5. Sheets: working papers { #sheets }

**Sheets** are spreadsheets inside the organisation that read the ledger live: functions such as
balances by account, period and book pull figures directly, so a working paper never goes stale.
Templates (lead sheets, accrual schedules) are versioned; each sheet keeps its versions and a
change log. See [Sheets: working papers](../user-guide/sheets.md).

## 6. Reports and exceptions { #reports }

- **Reports** — trial balance, balance sheet, profit and loss, aged receivables and payables,
  GST/HST and more, with comparisons, tracking columns and either book; save a layout to reuse
  it. Every figure drills down to its transactions. **Management packs** bundle reports with notes
  and an engagement report: [Management packs](../user-guide/management-packs.md).
- **Budgets** — [Budgets and budget vs actual](../user-guide/budgets.md); **projects** —
  [Projects and project profitability](../user-guide/projects.md).
- **Exceptions (assurance)** — rules check the books continuously: negative cash, journals posted
  straight to bank accounts, exempt codes on taxable accounts, possible duplicate payments and
  supplier invoices, accounts not mapped to GIFI, a missing Business Number or lock date,
  unbalanced conversion balances, the same person creating and approving, and more. Findings have a severity, link to the records and often propose a draft
  correcting entry. The Accounting menu shows a badge with the open critical and warning findings.
  Reference: [Assurance rules](../reference/assurance-rules.md).

## 7. Period close and year end { #close }

1. Clear the exceptions (or note why a finding is accepted).
2. Reconcile the bank, receivables, payables and the GST/HST control accounts to the returns.
3. Post accruals (with automatic reversal), depreciation and, at the year end, the CCA claim and
   tax adjustments.
4. Check the **adjusted trial balance** and the book reconciliation (difference 0.00).
5. Set the **lock dates** — *Everyone except advisers* for the client, *Everyone* when you are
   done ([Organisation admin guide — lock dates](organisation-admin.md#lock-dates)).
6. **Close the year**: Numo9 closes revenue and expense into retained earnings in each book and
   opens the new year: [Closing periods and the fiscal year](../user-guide/period-close-and-year-end.md).
