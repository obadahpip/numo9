# Sheets: working papers

Sheets are spreadsheets inside each organisation — lead schedules, reconciliations, notes —
kept next to the books instead of in Excel files on someone's computer. They live under
**Accounting › Sheets** (`/o/<organisation>/accounting/sheets`). Sheets are part of the Accounting
product (feature `accounting.sheets.read` / `.write`); people need the permission *Open working
papers* to see them and *Create, edit, rename and delete working papers* to change them.

## The sheets list

- **Search by name** finds a sheet as you type.
- **Period** shows the sheets whose period overlaps the month you choose; **Tag** and **From
  template** (Blank sheet or the template a sheet was made from — see Templates below) narrow
  the list further. **Clear filters** shows everything again.
- Each row shows the period, the tags, the template, the number of tabs and who changed the sheet
  last.
- **New sheet** asks for a name (unique in the organisation), an optional period and tags
  separated by commas ("Year-end, Bank"). The sheet opens with one tab, *Sheet1*.

## The workspace

| Part | What it does |
|---|---|
| Title row | The sheet's name, tags and the save state in words: *Saving…*, *Saved · 2 s ago*, *Offline — 3 changes kept, retrying*, *1 conflict — review the outlined cells*, *Read-only* |
| Toolbar | Undo, Redo, **Number format** (General, Number, Currency, Percent, Date, Text) for the selected cells, **Freeze** panes, **Comment**, **Keyboard shortcuts** |
| Formula bar | The active cell's address (or the selected range, e.g. `B2:D5`) and its content in full — formulas, long text |
| Grid | Column letters and row numbers; the selected cells are tinted, the active cell has a thick border |
| Tabs | Click to switch, double-click to rename, **+** adds a tab, **⋯** moves or deletes a tab |
| Status bar | **Sum · Average · Count** of the selected cells (numbers in your language's format) |

A sheet holds up to 10,000 rows × 200 columns (`A1` … `GR10000`).

### Typing values

Type in a cell (or in the formula bar) and press **Enter**. Numbers are read the way you write
them in your language — `1,234.50` in English, `1 234,50` in French — and also `$1,234.50`
(currency format), `(250)` (−250), `12.5%` (percent format) and dates like `2026-03-31` or
`31 mars 2026` (date format). Start with an apostrophe to keep something as text: `'0123`.

Formats show numbers like everywhere else in Numo9:

| 1234.5 as | English (Canada) | French (Canada) |
|---|---|---|
| General | 1234.5 | 1234,5 |
| Number | 1,234.50 | 1 234,50 |
| Currency | $1,234.50 | 1 234,50 $ |
| Percent (0.125) | 12.5% | 12,5 % |
| Date (2026-01-01) | 1 Jan 2026 | 1 janv. 2026 |

### Formulas

A formula starts with `=`. While you type a function name the formula bar lists the matching
functions (`=SU` → SUM, SUMIF) — **↑ ↓** to choose, **Tab** or **Enter** to insert; inside a
function the bar shows its arguments with the one you are typing marked and explained.

Functions: **SUM, SUMIF, AVERAGE, COUNT, COUNTA, MIN, MAX, ABS, ROUND, IF, IFERROR, AND, OR, NOT,
VLOOKUP, XLOOKUP**. References: `B3`, `$B$3`, ranges `A1:B9`, other tabs `Rates!A1` and
`'Lead schedule'!C4`. The operators and their order are Excel's (`-2^2` is 4). `ROUND` rounds
halves away from zero (`ROUND(2.675, 2)` = 2.68). The full rules are in the
[Sheets formula language](../architecture/sheets-formula-language.md).

Errors say what is wrong when you point at them (and screen readers read the reason):

| Error | Meaning |
|---|---|
| `#CIRC` | A circular reference — the cell path is shown, e.g. *D7 → D6 → D7*. Remove one of the references |
| `#REF!` | A tab that doesn't exist (renamed or deleted) or a cell outside the sheet |
| `#DIV/0!` | Division by zero (or an empty cell) |
| `#NAME?` | An unknown function |
| `#N/A` | VLOOKUP / XLOOKUP found no match |
| `#VALUE!` | A value of the wrong type, e.g. text in a sum of value arguments |
| `#NUM!` | A number out of range |
| `#ERROR!` | The formula can't be read, e.g. a missing bracket |

Your browser calculates while you type; when the sheet is saved, Numo9's server calculates the
same formulas with the same rules and keeps the values (they are what exports and later versions
use).

### Saving, and two people on one sheet

There is no Save button: changes are saved about a second after you stop typing, cell by cell.
If the connection drops, your changes stay in the page and are sent when it comes back
(*Offline — n changes kept, retrying*).

Two people can work on the same sheet. Changes to **different cells** are both saved, and you see
the other person's cells appear. If someone saved **the same cell** first, your change to that cell
isn't applied: the cell gets a dashed outline and, when you select it, a panel shows **Theirs** and
**Yours** — **Keep mine** saves your value over theirs, **Use theirs** takes their value. Every
other change you made is saved.

### Undo, copy and paste

**Ctrl+Z** undoes and **Ctrl+Y** (or Ctrl+Shift+Z) redoes the last 100 changes — a value and its
formula come back together; a paste or a cleared range is one step.

**Ctrl+C / Ctrl+X / Ctrl+V** copy, cut and paste. You can paste straight from **Excel** or
**Google Sheets**: the cells land from the active cell on, numbers and dates are read in your
language, formulas stay formulas. Pasting 10,000 cells takes a fraction of a second and is one undo
step. Copying from Numo9 gives Excel the formulas as written.

### Tabs, freeze panes and comments

- **Tabs**: **+** adds *Sheet2*, *Sheet3*…; double-click a tab (or **⋯ › Rename…**) to rename it —
  formulas on other tabs that name it are updated. **⋯ › Delete tab…** first lists the formulas that
  will show `#REF!`; the last tab of a sheet can't be deleted.
- **Freeze**: keep the first row, the first column, or every row / column before the active cell
  in place while the rest scrolls. The setting is saved with the tab.
- **Comments**: **Comment** (or **Shift+F2**) adds, changes or deletes the active cell's comment
  (2,000 characters). A small corner marks commented cells; the comment keeps who wrote it and when.

## Ledger values

A sheet can pull figures straight from the books, in the accounting or the tax book. Select a
cell and choose **Insert ledger value**: pick the account (or a range of codes for a trial
balance), the dates (this month, last month, this or last calendar year, or your own) and the
book; the formula is shown before you insert it, so you never have to type it.

| Function | Gives |
|---|---|
| `GL(account, from, to, [book])` | The account's movement between two dates |
| `GLBAL(account, date, [book])` | The account's balance at a date |
| `TB(range, date, [book])` | The trial balance of a range of codes ("5000:5999"; "*" = all) |
| `GLTAX(code, from, to)` | Tax posted with a tax code, or one tax (`gst_hst`, `qst`, `pst`) |
| `ASSETNBV(type, date, [book])` | Net book value of an asset type (tax book: closing UCC of the class) |

- Amounts are **debit-positive**, like the trial balance: revenue and liabilities are negative
  (write `=-GL("4000", …)` to show sales as a positive number). The book is `"accounting"`
  unless you write `"tax"` or `"both"` (the lines common to the two books).
- Ledger cells have a small blue corner marker. With such a cell selected, **Account
  transactions** opens the report behind the figure for the same account, dates and book.
- Values are worked out when the sheet opens. When someone posts a journal while the sheet is
  open, a banner says the ledger values are out of date and the cells turn grey and italic;
  **Refresh all** recalculates every tab in one go.
- Renumbering an account doesn't break a sheet: the formula follows the account and shows its
  new code.
- You only see figures you're allowed to see: without access to account balances (or to tax
  returns, fixed assets or the CCA schedule) a cell shows `#NOACCESS`.

Full rules: [Sheets ledger functions](../architecture/sheets-ledger-functions.md).

## Templates

**New from template** (on the sheets list) opens the gallery: the templates that come with Numo9,
those your accounting practice publishes for all its clients and your organisation's own. The
chips filter by who publishes them; search finds a template by name. Choose a template, then the
month (or the first and last day), the book and, if you like, the sheet's name — **Create sheet**
opens the new sheet with the figures of that period already filled in.

| Built-in template | What it shows | Ties to |
|---|---|---|
| Lead schedule | Assets, liabilities, equity, revenue and expenses: prior balance, movement, balance, checks | Trial balance |
| Bank reconciliation | Ledger balance of the bank account vs the statement, deposits in transit, outstanding cheques | Bank account balance |
| AR / AP reconciliation | Control account vs the aged receivables / payables total you enter | Control account balance |
| CCA continuity | Closing UCC per class (tax book) next to the register's net book value | CCA schedule, asset continuity |
| Loan continuity | Opening, advances less repayments and closing of the loan, vs the lender's statement | Loan account balance |
| Book reconciliation | Accounting net income to net income for tax | Book reconciliation report |

- Templates fill in the period's first and last day, the day before (opening balances), the book,
  your organisation's name and the accounts they need (the bank, AR, AP or loan account; the code
  ranges of each account type). If your chart has no such account, the cell stays empty and the
  rest of the sheet still works.
- A template's **published version never changes**: an improvement is a new version, and new
  sheets use the latest one. Sheets made earlier keep what they were made from (the list's *From
  template* filter shows it).

## Versions and sign-off

- **Versions** (toolbar) opens the timeline. **Save point** stores the whole sheet — every tab,
  value, format and comment — with the reason you give ("Before adjusting entries"). **Restore as
  a copy** makes a new sheet from any version, named "<sheet> (v2)"; the sheet you are in is never
  overwritten.
- The chips next to the title show **Prepared by** and **Reviewed by** with the person and the
  time. **Prepare** first, then someone else **Reviews** — you can't review a sheet you prepared.
  Each sign-off stores a version of what was signed.
- Changing anything after a sign-off (a cell, a tab) clears both sign-offs, and the sheet says so:
  the reviewer saw a different sheet. Prepare and review it again.

## Locked periods

When the general-ledger lock date (Settings › Lock dates) or a closed year covers a sheet's
period end, the sheet is **read-only** for you: a banner names the lock, and typing, pasting,
formats, comments, tabs and sign-offs are off. You can still read, copy, save a version and
restore a copy. To change the sheet, the period has to be unlocked first. An *advisers only* lock
still lets your accountant edit.

## Excel import and export

- **Import**: drop an Excel workbook (.xlsx, up to 25 MB) on the sheets list, or choose it. Each
  worksheet becomes a tab with its values, formulas, number formats, comments, merged cells,
  column widths and frozen panes. The file is checked first: it must really be an Excel workbook,
  and it's scanned for viruses — an infected file is refused, and if the scanner is busy the import
  waits for you to try again.
- Formulas Numo9 can't calculate (for example INDEX, SUMIFS, TODAY, whole-column references like
  `A:A`, other workbooks) are **never dropped**: the cell keeps the value Excel showed, gets a note
  with the original formula, and the import report lists every such cell.
- **Export to Excel** (toolbar) downloads the sheet with its formulas, formats, comments and
  merged cells; Excel recalculates the formulas when it opens the file. Ledger values (GL, GLBAL,
  TB…) are written as the amounts you see, with the formula in a note.

## Keyboard shortcuts

The same list opens in the sheet with **Ctrl+/** (⌘+/ on a Mac). In French the keys are named
as on French keyboards (Maj, Début, Fin, Pg préc.).


| Keys | Action |
|---|---|
| Arrow keys | Move one cell |
| Shift + arrow keys | Extend the selection |
| Ctrl + arrow keys (⌘ on a Mac) | Jump to the edge of the data |
| Tab / Shift+Tab | Move right / left |
| Enter / Shift+Enter | Move down / up (while editing: save and move) |
| Home / Ctrl+Home | Start of the row / cell A1 |
| End / Ctrl+End | Last filled cell of the row / of the sheet |
| Page Up / Page Down | One screen up / down |
| Ctrl+A | Select the whole sheet |
| Type | Replace the cell's content |
| F2 | Edit the cell (arrow keys move inside the text) |
| Esc | Cancel the edit |
| Delete / Backspace | Clear the selected cells (formats and comments stay) |
| Ctrl+C / Ctrl+X / Ctrl+V | Copy / cut / paste (also from Excel and Google Sheets) |
| Ctrl+Z / Ctrl+Y | Undo / redo (100 steps) |
| Shift+F2 | Comment on the cell |
| Ctrl+Page Up / Ctrl+Page Down | Previous / next tab |
| Ctrl+/ | This list of shortcuts (also the toolbar's **Keyboard shortcuts** button) |

Screen readers: the grid is announced as a grid with its size; moving announces the cell's
address, value and formula ("B3, 1,234.50, formula =SUM(B1:B2)"), and errors, comments and
conflicts are read as the cell's description.

## Good to know

- Sheets are working papers: nothing in a sheet posts to the ledger. Ledger functions (`=GL(…)`)
  come with L-02, templates, version history and the period lock with L-03, XLSX import and export
  with L-04.
- Very long text is cut at the cell's edge; the formula bar shows all of it (up to 32,767
  characters).
