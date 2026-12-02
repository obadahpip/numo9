# Receipt and bill capture

Capture is part of the **Accounting** product — it isn't a paid add-on. Receipts and bills that
arrive in your [documents inbox](../architecture/files.md) — emailed to your organisation's inbox
address or uploaded — are **read automatically**, and each one waits in the **capture inbox** as a
prefilled draft with a **confidence for every field**. Nothing is created until you confirm, and
confirming only ever makes a **draft**: nothing is posted, submitted or approved.

## Getting documents in

Go to **Purchases › Capture inbox** (`/purchases/capture`). When it's empty it shows your inbox
address with a **Copy** button: forward receipts and supplier bills to it, or upload them in the
**documents inbox**. PDFs and pictures (JPG, PNG, HEIC, TIFF, up to 25 MB) are read; other files
(spreadsheets, bank files) stay in the documents inbox only.

Each file is first checked for viruses, then read in the background, usually within a few
seconds:

- a PDF with text (most emailed bills) is read from its text;
- a scan or a photo is read with optical character recognition in **English and French**; turned
  pictures are put upright and skewed photos straightened first.

Files are read on **Numo9's own servers** (see the [data-residency
register](../security/data-residency-register.md)). Your organisation can ask for a paid reader
instead; it is used only once it is set up for your organisation and its region is allowed.

## Reviewing an item

Open an item from the list (or press **Enter** on it). The **split view** shows the document on the
left — zoom, rotate, page through — and the prefilled form on the right:

- **Create as** — a **bill** (the default), an **expense claim** (yours, with the file as its
  receipt) or a **fixed asset**;
- **Supplier** — found by the **Business Number** printed in the supplier's GST/HST number first,
  then by a name like one of your contacts; when there's no match you can **create the supplier**
  with the name and BN read from the document;
- **Supplier invoice no.**, **Date** (with the **period** and **tax year** it tags the file with),
  **Currency**, **Subtotal**, the **GST / HST / QST / PST** read, **Tax** and **Total**;
- **Account** — what you chose last time for this supplier (Numo9 learns it from your
  confirmations), or the supplier's default purchase account;
- **Tax code** — from where the supplier is (place of supply) and checked against the tax printed:
  an Ontario receipt with 13 % gets the HST purchase code.

Click a field and the place on the page it was read from is **highlighted**.

### Confidence

Every field shows a dot **and** a word:

| Confidence | Meaning |
|---|---|
| **High** (green) | 0.90 or more — read clearly and, for amounts, subtotal + tax = total |
| **Medium** (amber) | 0.60 to 0.89 — check it |
| **Low** (red) | below 0.60, or **Not found** — the cursor starts on these fields |

When the subtotal plus the tax isn't the total, the three amounts are Low and the form says so
("50.00 + 6.50 ≠ 57.50: check the amounts").

### Duplicates

Before anything is created, Numo9 checks the bills you already have (the [bills](bills.md) rules):

- the same **supplier invoice number** from the same supplier → **blocked**, with a link to the
  existing bill;
- a **look-alike** (same supplier, total within 1 %, date within 10 days) → a warning; choose
  **It's a different bill — confirm** if it is.

### When reading fails

A file that can't be read (it took too long, it's damaged, it's not a PDF or a picture) stays in
the inbox under **Read failed** with the reason — fill the form in yourself, or choose **Read
again**. A **password-protected PDF** can't be read: ask the sender for an unlocked copy.

## Batch mode: many receipts from the keyboard

The capture inbox lists the items oldest first with their supplier, date, total, lowest
confidence and status ("Ready" when every field is High).

| Key | In the inbox | In the review |
|---|---|---|
| **J** / **K** | next / previous row | next / previous item |
| **Enter** | open the row | confirm the draft (and open the next item) |
| **X** | select the row | — |
| **Shift+A** | select every item whose fields are all High | — |
| **Shift+Enter** | confirm the selected items as draft bills | — |
| **Tab** | — | Low fields first, then Medium, then High |
| **Esc** | — | leave a field (then J / K work) |

Bulk confirm takes only items whose **every field is High** and that pass the duplicate check; the
others stay to review.

## After confirming

The draft opens like any other: a [bill](bills.md) to approve, an [expense claim](expense-claims.md)
to submit, or a [fixed asset](fixed-assets.md) to register. The file is attached to it, and the
item moves to **Done**. **Not a bill** moves it to **Dismissed** — the file stays in the documents
inbox.

## Accuracy

The reader is measured on a labelled set of English and French receipts and bills; the latest
figures are in the [capture field accuracy report](../reference/capture-accuracy.md).

## Permissions

| Permission | Allows |
|---|---|
| `documents.capture.view` | See the capture inbox and the items |
| `documents.capture.confirm` | Confirm, dismiss or read again — plus the permission of what is created (`purchases.bills.write`, `purchases.expenses.own`, `assets.manage`; `contacts.contacts.manage` to create a supplier) |
