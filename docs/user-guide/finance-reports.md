# Finance reports and finance KPIs

FN-05 · Deliverable FN-05 (Loan & interest reports + finance KPIs). Five reports on loans, interest
and credit terms, in the accounting book and the tax book, a balance sheet that shows the current
portion of long-term debt where it belongs, and a **Finance** group of management KPIs.

Everything here is part of the **Finance** product (feature key `finance.reports.read`; creating a
suggested tax-adjustment draft needs `finance.reports.write`). Without it the reports, the KPI group,
the dashboard widget and the management-pack sections show a locked panel naming the product.

## Where the reports are

**Reports › Finance** lists them; they open in the same runner as every other report (period
presets, layouts, notes, favourites, PDF / XLSX / CSV exports headed with the organisation's display
and legal name).

| Report | What it answers | Parameters |
|---|---|---|
| **Loan continuity** | Every loan rolled forward: opening, additions, principal repaid, interest charged, interest paid, closing, **current portion**, **long-term portion** | Period, book |
| **Interest by loan and period** | Interest expense and income by loan (or by month): **accrued** (the P&L charge) vs **paid** (the cash), plus supplier interest, customer late interest, tax adjustments and any other entry on an interest account | Period, book, by loan / by month |
| **Loan schedule summary** | Each loan's balance, rate, next payment, maturity and the **cash its schedule needs in the next 12 months** (principal, interest), by loan or by month | As at |
| **Credit terms** | Discounts captured and missed, interest charged to customers and by suppliers, each against the GL accounts it posts to | Period, book |
| **Shareholder loans** | Amounts due to and from shareholders: balances, every movement with its journal, interest, and review points for the tax return | Period, book |

## The book switch

The period reports take **Accounting**, **Tax** or **Side by side**. Side by side shows every value
column as *Accounting · Adjustments · Tax*; the adjustments are the tax-adjustment journals of the
tax book (K-07) and nothing else — a tax figure is never calculated a second way. The loan schedule
summary has no book: a schedule is the same in both books.

## How the figures tie to the books

- **Loan continuity** — closing = opening + additions − principal repaid = the loan account's
  balance in the chosen book on the last day. A green strip says so; a difference is a warning.
  In the accounting book the report also compares each loan with its schedule (the amount financed
  less the principal posted) and warns when they differ.
- **Current portion** — the principal due within 12 months of the report date: the closing balance
  less the principal of the **active** schedule version's payments due after the 12 months (a rate
  change inside the window is already in the active version; an overdue payment stays current). A
  line of credit and a loan on a current account (shareholder loans) are current in full. A loan
  that starts after the report date is left out; a foreign-currency loan's schedule is converted at
  the report date's rate.
- **Interest** — every line of the interest accounts (each loan's interest account, the credit-terms
  interest expense, penalty and interest income accounts) is shown in exactly one row: the loan
  whose journal posted it, supplier interest, customer late interest, tax adjustments, or **Other
  entries** (a manual journal). The section total is therefore the GL movement of those accounts in
  the book.
- **Credit terms** — per row, the documents' figure, the GL movement of the row's accounts in the
  book, the part of it that is in one book only, and the difference (0.00 when the books hold what
  the documents say).

## Drill-down

A blue figure opens the drawer: for a loan, the **schedule lines** paid in the period (payment
number, date, principal, interest, status, journal) and a link to the loan, then the **journal
lines** of the account behind the figure — their total is the figure.

## Tax adjustment suggestions

Supplier interest flagged **not deductible** (FN-04) is an accounting expense the tax return adds
back (T2 Schedule 1, line 128, fines and penalties). On **Interest by loan and period** in the
**Tax** or **Side by side** book, the *Tax adjustment suggestions* card shows the period's amount
and the journal it needs: a tax-book-only *Tax adjustment* journal, Dr Retained earnings / Cr the
penalty account, category *Fines and penalties*. **Create draft** makes it once per period (a
second time opens the existing journal); a person reviews and posts it. After posting, the tax
book's interest is the accounting book's less exactly that amount.

## Balance sheet: current portion of long-term debt

When a loan sits on a long-term liability account, the balance sheet shows the part due within 12
months under **Current liabilities** as "Current portion of long-term debt — *loan*" and the rest
under **Long-term liabilities**, with a note. This is presentation only: nothing is posted, the
trial balance and the totals do not change.

## Finance KPIs

**Reports › Management KPIs**, group **Finance**: debt-to-equity, current portion ratio, average
cost of debt (Leverage); debt-service coverage, interest coverage (Debt service); discounts
captured, cost of forgone discounts (Credit terms). Formulas and data sources are in the
[KPI glossary](../analytics/kpis.md#the-kpis-group-finance). They are **Numo9 defaults** until the
client's finance KPIs are received and approved ([Client KPIs](../analytics/client-kpis.md#finance-kpis-fn-05)).
The dashboard widget **Finance KPIs** shows four of them for the month or year to date.

## Management packs

The pack builder offers **Financing** (one of the five reports for the pack's period and book) and
**Management KPIs — Finance** (the KPI tiles as a table); **Management KPIs — Inventory** is offered
the same way.
