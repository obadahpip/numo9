# Batches, serial numbers and expiry

*For bookkeepers and warehouse staff (H-06). Closes Xero gap #18 (no lot, serial or expiry
tracking).*

Numo9 can follow each unit of a tracked item from the day it is received to the day it is sold:
**by batch** (a lot number with manufacture and expiry dates — paint, food, cosmetics,
medicines) or **by serial number** (one number per unit — tools, appliances, devices). Quantities,
costs and journals work exactly as for other tracked items; batches and serial numbers add *which*
units moved.

## Turning it on for an item — Items › Details › Tracking

| Tracking | What every stock movement of the item must say |
|---|---|
| **None** (default) | Quantities only. |
| **Batch / lot** | The batch of what comes in (number, manufacture and expiry dates) and the batches taken out. |
| **Serial number** | One serial number per unit: each received once, in one location, issued once. |

Only tracked stock can be tracked by batch or serial number. **The tracking can't change once
the item has stock movements** — the movements already say which batches or serials moved (or
none). Numo9 says so (`409`); archive the item and add a new one instead.

## Receiving and issuing — the Batches / serials column

Stock adjustments and transfers show a **Batches / serials** column for lines of batch or serial
items. The cell shows how many are chosen against the line quantity — in red until they match.
Open the picker with the cell or **Ctrl+B** from any cell of the line.

**Serial numbers**

- **Paste many** — copy a column from a spreadsheet or a packing list: one per line, or separated
  by commas, tabs, semicolons or spaces. Numbers already in the list are dropped and named.
- **Range** — prefix, from, to and digits: `SN-`, 1, 100, 3 → `SN-001 … SN-100` (at most 10,000
  at once).
- **Scan** — the camera reads one barcode at a time; each read adds a serial until you stop.

**Batches**

- On a line bringing stock in, type the batch number with its manufacture and expiry dates (a new
  batch), or an existing batch number (its dates must agree; missing dates are filled in).
- On a line taking stock out, **Suggest (first expiry first)** fills the batches with stock at the
  location, the earliest expiry first; expired batches are skipped and named.

Goods receipts, bills, invoices and credit notes take the batches / serials chosen for their lines
(API `inventory/line-tracking`). An invoice line of a batch item without chosen batches takes the
first-expiry-first-out suggestion automatically; a serial item always needs its serial numbers.

## The rules Numo9 enforces

- A **serial number exists in one location only**, with quantity 1, and **can't be issued twice**
  — even when two people post at the same moment (the serial is locked while it is checked).
- A serial number is unique **per item**: the same number on two different items is fine.
- A **returned serial** (credit note, reversal) re-enters stock and can be sold again; a negative
  adjustment marks it **scrapped**.
- A batch's quantity at a location never goes below zero.
- A transfer moves the same batches / serials out of the source and into the destination; its
  reversal moves them back.
- **Issuing an expired batch** (a sale or an assembly) **warns** by default; your organisation can
  **block** it (Inventory › Settings › Batches and expiry). Write-offs (reason *Expiry*) and
  transfers to quarantine are always allowed.

## Expiry chips and alerts

Batches show an **amber** chip when they expire within 30 days ("2026-12-20 · 18 days") and a
**red** chip once expired. Every day Numo9 tells the owners, admins and accountants about each
batch **with stock** that expires within the organisation's alert days (default 30; Inventory ›
Settings › Batches and expiry) — once — and again once it has expired. The notification links to
the item's Batches/Serials tab.

## Item tab — Batches/Serials

The tab lists a batch item's batches per location (made, expiry chip, on hand) or a serial item's
serial numbers (status, location, last moved). **In stock only** is on by default. Each row opens
the traceability report.

## Traceability — Inventory › Traceability

Look up a batch or a serial number (by number or item code):

- **Where it came from** — the receipts that brought it in, with the supplier and a link to the
  document.
- **Where it went** — every sale, return, write-off and transfer (from → to), with the customer
  and a link to the document. **Customers (recall list)** sums what each customer received, net
  of returns.
- A serial number also shows its **whole chain** in date order — for example received, sold,
  returned, sold again.

Reversed movements are tagged and net out of the sums.
