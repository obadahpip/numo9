# GIFI mapping and the T2 export (tax book)

The **GIFI** (General Index of Financial Information) is the CRA's list of four-digit codes a
corporation's financial statements are reported on in its T2 return: **Schedule 100** (balance
sheet, codes 1000–3849), **Schedule 125** (income statement, 7000–9999) and **Schedule 141** (the
notes checklist). In Numo9 every account carries a GIFI code. The export builds the schedules from
the **tax book** and gives you a CSV and a GIFI file for your T2 preparation software. Open it from
**Tax → GIFI mapping and T2 export** (`/o/<org>/tax/gifi`).

The screen is part of the **Tax** product. You need **See GIFI mappings and the T2 export…**
(`tax.gifi.view`) to open it and download the files, and **Map accounts to GIFI codes and answer
Schedule 141** (`tax.gifi.map`: practice admins, accountants, owners, admins and accountant
delegates) to change mappings. Reviewers and read-only staff can see everything and download.

## Terms (English / French)

| Term | French | What it is |
|---|---|---|
| GIFI | IGRF (Index général des renseignements financiers) | The CRA's codes for financial-statement lines |
| GIFI mapping | Correspondance IGRF | The GIFI code an account's balance is reported on |
| Schedule 100 / 125 / 141 | Annexe 100 / 125 / 141 | Balance sheet / income statement / notes checklist of the T2 |
| Tax book | Livre fiscal | The books as filed for tax (K-07): accounting entries plus tax-only adjustments such as CCA |
| Tie-out | Rapprochement | Checking the export against the tax-book trial balance |

## Every account is mapped from the start

The Canadian chart of accounts template gives every account a GIFI code that fits its type, so a
new organisation starts at **Unmapped: 0**. You only map:

- accounts you add yourself. A **sub-account** you add without a code uses its parent's code
  (shown as "Inherited from 6010"). Give it its own code only when it should be reported on a
  different line;
- accounts whose code you want to change.

Renumbering an account doesn't change its mapping.

## The mapper

On the left are your accounts, with the GIFI code in force on the date at the top of the screen
(by default your last year end), where the code comes from, and each account's tax-book balance
for the year. While anything is unmapped, the **Unmapped only** filter is on and the badge shows
**Unmapped: n**. An unmapped account that has a tax-book balance shows **Blocks export**.

On the right are the GIFI codes, grouped by schedule and section. Search by number (`85`) or by
words (`meals`). When the selected accounts all have the same type, you only see the codes that
fit that type.

To map:

1. Select one or more accounts (or **Select all shown accounts**).
2. Choose a code on the right, or drag the accounts onto it. Numo9 also suggests a code for each
   unmapped account. The suggestion comes from the template name, from words in the account name
   (in English or French, for example "Meals – client lunches" → 8523), or from the account
   type. **Accept n suggestions** maps every selected account to its suggestion.

Each account is mapped or refused on its own, and the badge updates straight away. Numo9 refuses:

- a code from the wrong statement. A balance-sheet account (asset, liability, equity) maps to
  1000–3849, and a revenue or expense account maps to 8000–9999 (or 7000–7020 for other
  comprehensive income). For example, a revenue account can't map to 1000;
- a code from a section that doesn't fit the account type, such as a liability on an equity
  line;
- total lines (1599, 2599, 3499, 3620, 3640, 8299, 9368, 9999…). Numo9 computes these and never
  maps them.

**New mappings apply from** is for a change during a year. Leave it empty to change the account's
own code for every year. Give it a date to keep the old code for exports dated before that day
and use the new code from that day on. An export always uses the mapping in force on its year
end.

## The export

**Export for T2…** opens the export for a tax year end. It reads the tax book for that fiscal
year:

- balance-sheet accounts use their balance on the year end;
- revenue and expense accounts use their movement over the year;
- the year-end roll to retained earnings is left out, so a closed year and an open year give
  the same schedules.

Each GIFI line is the total of the accounts mapped to it. Lines are signed the way the CRA
expects: assets and expenses are positive for a debit balance, and liabilities, equity and
revenue are positive for a credit balance. Contra accounts, such as accumulated amortization and
the allowance for doubtful accounts, come out negative.

Numo9 computes the totals: 1599, 2008/2009, 2178/2179, 2589, **2599 total assets**, 3139, 3450,
**3499 total liabilities**, **3620 total shareholder equity** and **3640 total liabilities and
shareholder equity** on Schedule 100, and 8089, **8299**, 8518, 8519, 9367, **9368**, 9369,
9970 and **9999 net income** on Schedule 125. The retained-earnings lines work like this:

- 3660 (start) is the retained earnings account plus any earlier-year income that was never
  rolled;
- 3680 is the year's net income;
- 3700 and the lines after it are dividends and other movements;
- 3849 (end) is reported on the balance sheet as 3600.

Before you download anything, the dialog shows the **tie-out to the tax-book trial balance**.
Total assets, total liabilities, equity including the year's earnings and net income are each
compared with the trial balance, and the dialog says **Tax-book TB = export** when every
difference is 0.00. It also shows the check *total assets (2599) = total liabilities and equity
(3640)* and the trial balance totals.

You can't download while an account with a tax-book balance is unmapped. The dialog lists those
accounts instead (the API answers 409 `tax.gifi.blocked`). Map them in the mapper and open the
export again.

## Schedule 141

The dialog also shows the Schedule 141 answers for the year. Until someone saves them, Numo9
fills in defaults:

- if your organisation has a practice, the statements were prepared by that practice under a
  compilation engagement (formerly Notice to Reader), and the accountant has a professional
  designation;
- if it has no practice, they were prepared by the corporation without an accountant's report;
- notes were prepared, there is no reservation, and the other flags are no.

To save other answers, send them to `PUT /api/v1/o/<org>/tax/gifi/schedule-141?year_end=…`. They
appear in the CSV.

## The files

- **CSV** (`gifi-<organisation>-<yyyymmdd>.csv`) has a heading row
  `schedule,code,description,amount,total`. Then come the Schedule 100 lines and the Schedule 125
  lines, in dollars and cents with total lines flagged, and then the Schedule 141 answers
  (`141,key,question,answer`). The file is UTF-8, so spreadsheets show accented letters
  correctly.
- **GIFI file** (`.gfi`) is for T2 software. It is plain ASCII with one `CODE,AMOUNT` record per
  line and Windows line endings (CRLF). Amounts are in **whole dollars** with a leading minus for
  negatives, Schedule 100 comes before Schedule 125, and lines that are zero are left out. The
  required totals (2599, 3499, 3620, 3640, 8299, 9368, 9999) are always included. Each line is
  rounded to the dollar first, and the totals are added up from the rounded lines. If rounding
  leaves the balance sheet a dollar or two out of balance, Numo9 adds the difference to **3740
  Other items affecting retained earnings**, so 2599 still equals 3640.

## Good to know

- Only the tax book is exported: an amortization posted to the accounting book only isn't in the
  T2 figures, and a CCA claim posted to the tax book is (see
  [The CCA schedule and claim](cca-claim.md)).
- Every mapping change is in the audit log.
- If you map an account to other comprehensive income (7000–7020), the export adds it to net
  income on 3680, because Numo9 has no accumulated other comprehensive income line in equity.
