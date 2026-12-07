# Move from Xero to Numo9

**Move to Numo9** brings an organisation's books from Xero into Numo9: the chart of accounts,
contacts, items and fixed assets, the opening balances at your conversion date, the invoices,
bills, payments, bank transactions and journals after it — and then proves, account by account
and month by month, that Numo9 shows the same figures as Xero. Nothing is written to your books
until you import, and nothing is final until the difference with Xero is **0.00** and you
finalise.

Open **Settings → Data → Move to Numo9** (`/o/<org>/settings/data/move-to-numo9`). You need the
**Move books in from Xero** permission (`data.import`); owners and admins have it.

## Before you start

- **Choose the conversion date** — the first day your books are kept in Numo9, usually the first
  day of a month or of your fiscal year. Everything before it arrives as **opening balances**;
  everything from it as the documents themselves.
- **Set up the organisation** — its province (it decides the tax codes and the defaults of the
  accounts) and its GST/HST registration: an organisation that charged GST/HST in Xero claims the
  input tax credits on its bills in Numo9 too.
- **Approval limits** — the bills and journals you bring in are approved as you, so your approval
  limits must cover them (Settings → Roles). A refusal is listed in the dry run with its reason.
- **Keep Xero open** until you finalise: you may need to export a file again.

## 1. Export your files from Xero

Export each list as CSV (or Excel) and save the file as it is — Numo9 reads any column order,
UTF-8 or Windows encodings, and day-first or month-first dates. For each report, set the date
the way the list below says and export it as Excel.

| File | What to export | Needed for |
|---|---|---|
| Chart of accounts | The full chart, archived accounts included | Everything |
| Contacts | All contacts, archived included | Documents, payments |
| Items | The items list (with quantities for tracked items) | Items, opening stock |
| Sales invoices and credit notes | Every invoice and credit note from the conversion date (one row per line) | Sales |
| Bills and supplier credits | Every bill and supplier credit from the conversion date | Purchases |
| Manual journals | The manual journals from the conversion date | Journals |
| Account transactions | Every account, from the conversion date to your last month-end | Payments, bank transactions |
| Fixed asset register | Registered assets with their book settings | Fixed assets |
| Trial balance | **As at the day before the conversion date**, then one at **every month-end** after it | Opening balances, tie-out |
| Aged receivables detail | **As at the day before the conversion date** | Open invoices |
| Aged payables detail | **As at the day before the conversion date** | Open bills |
| Tax rates | The tax rates page copied to a spreadsheet (name, rate, components) | Tax codes |
| Payroll year-to-date | From the payroll system you used: each employee's totals for the year so far | Payroll maxima |

Xero doesn't keep Canadian payroll: the payroll file comes from your payroll provider. Its
columns are the employee (name or number), gross pay, pensionable and insurable earnings, CPP,
CPP2, EI (QPP and QPIP in Quebec) and income tax, and the employer's share when you have it.

## 2. Add the files and check them

Pick the conversion date and **Start**, then drop the files on the page. Each file shows what
Numo9 found: its **type**, encoding, date format, the report date ("as at") of a report, and the
first rows. Correct a type or a date format when Numo9 guessed wrong. When a file's columns don't
have Xero's names, **map the columns** once — Numo9 remembers the mapping for your practice and
uses it for the next client.

The checklist at the top tells you which files are still missing.

## 3. Review the mappings

Numo9 proposes how each thing from Xero lands in Numo9, **with the reason** — nothing is changed
silently. Accept, change or skip each proposal.

- **Accounts** — the Numo9 type of each Xero account and its **retypes**: an "Inventory" account
  that Xero kept as a current asset becomes an inventory account; goodwill, software and licences
  become intangible assets; Xero's 3-digit system accounts (610, 800, 820, 960…) get a code that
  sorts with their section. Xero keeps all sales tax in one account, **820**: Numo9 proposes how
  its balance splits into GST/HST payable, input tax credits, PST and QST. Retypes, renumbers and
  the split are accepted one by one.
- **GIFI** — every account gets a suggested GIFI code with how sure Numo9 is.
- **Tax codes** — each Xero rate is matched to the Numo9 code that was valid on each document's
  date (a rate that changed — Nova Scotia's HST, Manitoba's RST — is matched by date, never to
  today's rate). "Exempt" rates ask whether the supply was zero-rated or exempt. Expense accounts
  Xero left on "Tax Exempt" get your province's purchase rate as their default.
- **Contacts** — the roles (customer, supplier) found on the documents, and **duplicates** — two
  Xero contacts with the same name, email or tax number: merge them or keep both.
- **Items and fixed assets** — the accounts of each item and its opening stock; each asset's
  **CCA class** with the reason (furniture → class 8, computers → class 50…), its opening
  accumulated amortization and the UCC carried in.

## 4. Run the dry run

The **dry run** does the whole import and then throws it away: the report shows what would be
created, updated, skipped (voided documents, report totals) or **rejected** — each rejected row
with its file, its row number and the reason. The import stays blocked while any row is rejected:
fix the file or the mapping, and run the dry run again. Export the report as CSV, Excel or PDF
to work through it with your client.

## 5. Import and reconcile

**Import now** runs the import in the background; you can leave the page — you'll get a
notification when it's done. Everything goes through Numo9's own rules: invoices and bills are
approved and posted as if entered by hand (lock dates, approval limits, the cash checks), and
every record keeps the Xero file and row it came from.

Then **Compare with Xero**:

- the big figure is the **difference with Xero** — it must be **0.00**;
- the strip shows the **opening** (the day before the conversion date) and **every month-end**
  with a trial balance; pick one to see every account: Xero's opening, movement and closing,
  Numo9's balance and the difference, sorted by code;
- click an account to see Xero's trial balance rows and Numo9's lines of the month, and
  **Explain this difference** for where it first appears and a matching line when there is one;
- the receivables and payables of each contact are compared with their control account too.

Below it, the **exceptions** Numo9 found in the imported books (a cash account below zero,
expense journals without a contact, missing Business Number…) by severity, with **Create draft
correcting journal** where a correction can be proposed — it is saved as a draft for you to
review and post. **What the import wrote** lists every record created or changed with its source
file and row and the values before and after, and exports it.

Made a mistake? **Undo the import** (with a reason) reverses or removes everything it wrote —
documents voided, journals reversed, opening balances taken out — so you can start again.

## 6. Finalise

The checklist must be all done: the difference is 0.00, no row was rejected, every mapping
decision is made and every account has its GIFI code. Type the organisation's name to confirm
and **Finalise**: every module is locked up to the day before the conversion date (for everyone
except your accountants), archived Xero accounts are archived, and the owners are notified. The
import can't be undone after this — corrections are journals, as in any closed period.

## For accountants running several migrations

- **Practice → Migrations** lists the client organisations moving from Xero with their stage,
  difference and how ready each one is; click a stage to see its organisations.
- Operators can run a migration from a folder of exports:
  `manage.py import_xero --org <id or name> --dir <folder> --conversion-date 2026-07-01 --dry-run`,
  then without `--dry-run`; `manage.py tieout <org> <date>` and
  `manage.py undo_import_batch <batch id> --reason "…"`.

## Troubleshooting

| You see | What to do |
|---|---|
| "There's no trial balance as at …, the day before the conversion date" | Export the trial balance at that date and add it. |
| "This report is as at …: the open documents must be as at …" | Export the aged receivables / payables again at the day before the conversion date. |
| "… is a credit, not a document owed" | An open credit note or overpayment at the conversion date: enter it as a correcting opening journal after the import. |
| "The tax rate … wasn't valid on …" | The document used a rate after it ended: choose the code to use on the Tax codes tab. |
| "Code … is already Numo9's … account" | Give the Xero account another code on the Accounts tab. |
| "You don't have an approval limit for bills…" | Ask an owner to raise your approval limit, or let someone who has one run the import. |
| "… pays no open bill" | A supplier overpayment: enter the bill or a supplier credit first. |
| "This … isn't complete in the export" | Export the account transactions of **every** account, not only the bank accounts. |
| A difference in one account at one month-end | Open it and **Explain this difference**: a document changed in Xero after the export, a missing file, a rounding cent on a document (listed in the dry run). |
| The opening doesn't balance | Numo9 never adds a balancing line: export the trial balance again; Xero's "Historical adjustment" balance is imported as it is, for you to correct. |
