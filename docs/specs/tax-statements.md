# Tax-purpose statements — presentation (K-08)

Status: draft for review by the project lead and the client's accountant. The statement layouts
of `numo9.corptax.statements` (K-08-T02) and the builders of `numo9.corptax.statement_builder`
implement this presentation; the tests use the T2 fixture of G-08-T18.

## Plain-language explanations (K-08-T09)

**Review: pending — project lead.** On the side-by-side statements every line with an adjustment
opens to one row per reason: the label (for a Schedule 1 category, its K-07 name and line number),
the sentence below, the amount and the journals behind it. The strings live in
`numo9.corptax.statement_explanations.EXPLANATIONS` (translated, en-CA and fr-CA); a category
added later without its own sentence shows its K-07 description. Changing a sentence is a string
change only — the figures don't depend on it.

### Income statement — Schedule 1 categories (K-07-T04)

| Key | Schedule 1 line | Label | Sentence |
|---|---|---|---|
| `amortization` | 104 | Amortization added back | Amortization in the books isn't deductible for tax — it is added back, and tax uses capital cost allowance (CCA) instead. |
| `cca` | 403 | Capital cost allowance claimed | Tax allows capital cost allowance (CCA) on the asset classes instead of book amortization; the claim reduces net income for tax. |
| `meals_entertainment` | 121 | Half of meals and entertainment removed | Only half of meals and entertainment is deductible for tax, so the other half is removed from the expense. |
| `fines_penalties` | 128 | Fines and penalties removed | Fines and penalties are never deductible for tax, so they are removed. |
| `income_tax_expense` | 101 | Income tax booked, added back | Income tax recorded in the books isn't an expense for tax — it is added back; the income tax for the year is computed below from net income for tax. |
| `charitable_donations` | 112 | Donations added back | Charitable donations aren't an expense for tax — they are added back and claimed as a deduction from taxable income (Schedule 2) instead. |
| `reserves_end` | 125 | Reserve at year end added back | A reserve set up in the books (for example for warranties) isn't deductible until it is actually paid, so the year-end reserve is added back. |
| `reserves_start` | 414 | Reserve at start of year deducted | Last year's reserve was added back then; it is deducted this year so the same amount isn't taxed twice. |
| `other_addition` | — | Other amount added | Another amount the accountant added to net income for tax (see the journal). |
| `other_deduction` | — | Other amount deducted | Another amount the accountant deducted from net income for tax (see the journal). |
| `accounting_only` | — | Entries in the accounting book only | Entries recorded only in the accounting book without a tax category — review them and choose a Schedule 1 category. |
| `tax_only` | — | Entries in the tax book only | Tax adjustments recorded without a Schedule 1 category — review them and choose one. |

### Balance sheet

| Key | Schedule 1 line | Label | Sentence |
|---|---|---|---|
| `capital_assets_at_ucc` | — | Assets at undepreciated capital cost | Tax shows capital assets at their undepreciated capital cost (UCC) by CCA class instead of cost less book amortization. |
| `income_tax_payable` | — | Income tax for the year added | The income tax computed for the year (and any earlier year's tax not yet paid) is owed to the government; the books hold it only once it is confirmed and posted. |
| `income_tax_current_year` | — | Income tax for the year deducted | This year's earnings are shown after the income tax computed for the year. |
| `income_tax_earlier_years` | — | Earlier years' income tax deducted | Earnings of earlier years are shown after the income tax provided for those years. |
| `one_book_entries` | — | Entries in one book only | Entries recorded only in the accounting book or only in the tax book (tax adjustments) — open the book reconciliation to see them. |

### Computed lines

| Key | Schedule 1 line | Label | Sentence |
|---|---|---|---|
| `net_income_for_tax` | — | Net income for tax | Accounting net income plus the amounts tax doesn't allow, minus the deductions tax allows — Schedule 1 of the T2 return. |
| `income_tax` | — | Income tax computed | Federal and provincial income tax on taxable income, from the corporate tax computation (small business deduction applied where eligible). |
| `net_income_after_tax` | — | Net income after tax | Net income for tax less the income tax computed for the year. |
