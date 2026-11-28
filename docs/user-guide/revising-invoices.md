# Revising an invoice

In Numo9 a posted invoice can be **edited**. Saving the change creates a **revision**: invoice
101 becomes **101-1**, then 101-2 if you revise it again. The original stays in the invoice's
history, the ledger is corrected for you, and the customer's link always shows the current
version.

You need *Approve, post and void invoices* (`sales.invoices.approve`) to revise an invoice, as
saving a revision posts journals.

## When to revise, void or credit

| You want to… | Use |
|---|---|
| Correct a price, a quantity, a tax code, a description, the dates or the reference | **Edit** (a revision) |
| Cancel the invoice entirely | **Void** — the invoice keeps its number and its journal is reversed |
| Give the customer money back, or reduce what they owe for goods returned | A **credit note** |

An approved, sent, partially paid or paid invoice can be revised. A draft is simply edited, and a
void invoice can't be revised.

## Revising, step by step

1. Open the invoice and choose **Edit** in the action bar.
2. The form opens again with the notice *"Editing a posted invoice creates revision 101-1. The
   original stays in history."*
3. Make the change: a line's quantity or price, a tax code, a line added or removed, the dates,
   the reference or the notes.
4. Say **why**. Pick what changed — **Price correction**, **Quantity**, **Tax** or **Other** — or
   type the reason yourself. The reason is required: **Save revision** without one points you
   back to the field and nothing is saved. The reason is kept in the history and the audit log.
5. Choose **Save revision**. Numo9 works out exactly what saving will post and asks you to
   confirm, for example:

    > AR for Acme −113.00 · GST/HST −13.00 · Reverses JE 1045 · Posts JE 1046
    >
    > Invoice total 1,130.00 → 1,017.00 (−113.00).

    These figures come from the server running the revision and rolling it back, so they are
    exactly what is posted. **Back to editing** (the highlighted button) saves nothing.
6. Choose **Save revision 101-1**. The invoice now shows **Invoice 101-1** with a purple
   **Revised** badge.

**Cancel revision** leaves revision mode and puts the invoice back as it was.

## What happens in the ledger

Saving a revision does three things in one step, so the books are never half-changed:

- the previous version's journal is **reversed** (on its own date, so the old posting nets to
  zero where it was);
- the new version's journal is **posted** (on the invoice date);
- both journals are linked to the revision, and the revision's number (101-1) is taken.

Even a change that only touches a description reverses and reposts — the amounts don't move,
but the history shows what was issued when.

Accounts receivable, statements, reminders, AR aging and the GST/HST, PST and QST reports all
use the **current** revision: after revising 1,130.00 to 1,017.00, the tax report for the period
shows 1,017.00 only.

## Payments and customer credit

Payments already applied to the invoice stay applied. If the customer has paid more than the new
total, the difference becomes **customer credit** held for that customer; the confirmation says so: *"113.00 already paid is more than the new total: it will be held as
customer credit for Acme."* Raising the total leaves the extra amount due.

The customer can be changed only while no payment, credit or credit note is applied to the
invoice. The currency never changes: void the invoice and invoice again.

## Lock dates and filed GST/HST periods

- If the invoice (or the version it replaces) is dated on or before the **sales lock date**, the
  revision is refused and the message names the lock. Ask an adviser to move the lock, or credit
  the customer instead.
- If it is dated in a **filed GST/HST (or QST) period**, the revision is refused naming the
  period — and a choice appears: *Report the tax difference on the next open GST/HST return
  (late adjustment)*. With it, the filed return stays exactly as filed and the tax difference is
  reported on your next open return.

## History, revisions and what changed

- The **Revisions** selector (101 · 101-1 · 101-2) sits under the invoice heading. Choose a
  revision — or use the **left and right arrow keys** — to see it. A superseded revision is shown
  read-only, as it was issued, with the date it was replaced and its own PDF (watermarked
  *Superseded*). **Open the current version** goes back to the editor.
- The **History** panel beside the totals lists every revision, newest first: who saved it and
  when, the reason, the total and tax, the reversal and posted journals, *Current* or
  *Superseded*, and a link to its PDF.
- **Compare 101 with 101-1** (in the history, and under a superseded revision) shows what
  changed: each line added, removed or changed — the changed values highlighted, the old value
  struck through — with its amount difference, the invoice fields that changed, the tax per
  component and the total and tax differences.

The PDF of a revision carries the stamp *"Revision 1 of invoice 101 — supersedes the version
issued on 26 Oct 2026"*.

## When someone else saved first

If a colleague saves a revision while you are editing, your save is refused — nothing is
overwritten — and a dialog says who saved what and when: *"Dana Fox saved revision 101-1 2
minutes ago — reload to continue."* Your own changes are not lost:

- they are shown in the dialog as text, and **Copy my changes** puts them on the clipboard;
- **View their changes** shows what your colleague changed;
- **Reload** loads their version. You stay in revision mode with your reason, so you can apply
  your changes again and save.

## What your customer sees

The **View invoice** link of an invoice email always leads to the current revision. When the
customer opens a link sent before the invoice was revised, they land on a page that says
*"This invoice was revised"*, names the invoice the link was for and the current one, shows the
amount due and opens the current PDF.

Every revision is in the audit log (*sales.invoice.revised*) with the field changes, the reason
and the journals.
