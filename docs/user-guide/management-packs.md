# Management packs and engagement reports

*For accountants and advisers. K-06 (management pack & adviser templates).*

A **management pack** is one PDF for the board, the owner or the bank: a cover, a contents page,
the reports you choose, your commentary and — for a year-end — the engagement report. You build a
pack once and generate it for every period.

Open **Reports → Management packs** (`/o/<organisation>/reports/packs`).

## Building a pack

1. Type a name and select **New pack**. It starts with the profit and loss, the balance sheet and
   key figures.
2. **Add a section** from the list on the left: any of the pack reports (profit and loss, balance
   sheet, cash flow, retained earnings, trial balance, aged receivables and payables, budget vs
   actual, book reconciliation), **Key figures**, **Commentary** and the **Engagement report**.
   Other modules add their own sections here (for example financing or inventory analytics);
   a section your package doesn't include is greyed out.
3. Put the sections in order: drag them, use ↑ / ↓, or focus a section and press **Alt+↑** /
   **Alt+↓**. The order you save is the order of the PDF; the thumbnails on the right follow it.
4. Select a section to set its options — the report, the commentary's heading and text, the
   engagement report's type, signing accountant, report date and framework, or a title of your
   own.
5. Under **Cover and contents**, choose whether the cover and contents pages print, the cover's
   title and subtitle, and whether the practice serving the organisation appears on the cover.
6. **Save pack**.

## Generating and publishing

**Generate pack** asks for the period (empty = last financial year, or the pack's default) and the
book (accounting or tax). The pack is generated in the background — follow it in the job tray —
from **one snapshot of the ledger**: every section shows the same figures, and the run records
when they were read. A pack of the standard sections takes under 10 seconds.

The organisation's **legal name** is required (organisation settings): without it the run fails
and says so.

Every generated pack is a **draft**: each page carries "Draft — not for distribution". When it is
final, select **Publish**. Numo9 prints the pack again from the same snapshot, without the
watermark, and freezes it: later postings never change a published pack. To include new figures,
generate a new run.

## Engagement reports

Numo9 ships its own wording for the **Compilation engagement report (CSRS 4200)**, the **Review
engagement report** and the **Notice to reader** (legacy, for periods ended before
14 December 2021). The wording is marked **pending client review** until your practice's signing
CPA approves it — see [Engagement report wording](../reference/engagement-report-wording.md).

To use your practice's own wording, open **Reports → Engagement templates**, select a version and
**Edit as a practice version** (you work through your practice and need the practice settings
permission). Placeholders show as chips — legal name, period start and end, practice name,
signing accountant, report date, framework — and **Insert** adds one where your cursor is. An
unknown placeholder is shown in red and blocks publishing. **Preview** shows the text with this
organisation's values. **Publish** makes it the version every pack of your client organisations
prints; a published version never changes — editing starts a new draft.

French wording arrives in Phase 6; until then French packs print the English wording.
