# Batch payments and cheques

Pay many supplier bills in one go — by an **EFT file** your bank processes (CPA Standard 005), by
**printed cheques**, or as **bank payments** you have already made — and keep a **cheque
register** of every cheque you issue.

## Before your first EFT batch

EFT needs two things your bank gives you when you sign up for its EFT (direct payments) service:

- **EFT settings of the bank account** (`PUT /api/v1/o/<org>/eft-settings/<bank account>`): the
  **originator ID** (10 characters), the **destination data centre** (5 digits), your **short
  name** (up to 15 characters) and **long name** (up to 30) as payees will see them, the
  **return account** (institution 3 digits, transit 5 digits, account up to 12 digits) where
  rejected payments come back, and the **transaction code** (450 — accounts payable — unless your
  bank says otherwise). The originator ID and account numbers are stored encrypted and shown
  masked (`••••5678`).
- **Bank details of each supplier** you pay by EFT (`PUT /api/v1/o/<org>/suppliers/<supplier>/bank-details`):
  institution, transit and account number. A supplier without them can't be chosen for an EFT
  batch — the builder says so next to each of their bills.

Optionally choose an **EFT clearing account** (a bank account of type *Clearing*): EFT payments then
sit in it until the bank confirms the file, and confirming moves the total to the bank account.

For cheques, enter the bank account's **transit and institution numbers** and the **account number
printed on the MICR line** of your cheques, and the number of your first cheque.

## Building a batch

Open **Purchases → Batch payments** (`/o/<org>/purchases/payment-batches`) and choose **New batch**.

1. **Pay from** — the bank account; **Pay by** — *EFT file*, *Cheques* or *Bank payment*;
   **Payment date** and an optional **Reference**.
2. Narrow the bills awaiting payment with the chips — **Due ≤ 7 days** (due within a week or
   overdue), **Overdue**, **Discount ends soon** (an early-payment discount ending within 3 days)
   — or search for a supplier or bill number.
3. Tick bills, or **Select all shown**. Each is paid what it owes; a bill with an open
   early-payment discount shows a **Save …** badge with its countdown and is paid the discounted
   amount — the discount itself is worked out when the payment posts, from the batch's payment
   date (see [Early-payment discounts](early-payment-discounts.md)). Change an amount to pay part
   of a bill.
4. The **totals bar** keeps the number of bills and suppliers, the discounts and the amount to pay
   in view. **Create batch** saves it as a *Draft*: nothing is posted yet.

## EFT batches

On the batch, **Generate EFT file**:

- every payment posts — **debit Accounts payable** (the supplier) by what it settles, **credit the
  bank account** (or the clearing account) by the cash paid, and **credit Purchase discounts
  received** by any discount — and each bill becomes *Partially paid* or *Paid*;
- the CPA 005 file is written: one header, the payments (one per supplier, six to a record) and the
  trailer with the totals, in 1464-character records. Its **file creation number** is the bank
  account's next one — the same number is never sent twice unless that batch is cancelled. If payroll direct deposit (see
[Direct-deposit file](direct-deposit-file.md)) uses the same originator ID on the same bank
account, the numbers its files used are skipped too: both kinds of file are written by the same
shared CPA 005 builder.

**Download** the file and upload it in your bank's business banking. Compare the **SHA-256
checksum** shown with the one your bank shows, if it does. Then **Mark as sent**, and **Confirm
with the bank** once the bank has processed it (with a clearing account, this posts the transfer
from the clearing account to the bank account).

Support can check any file with `python manage.py validate_cpa005 <file>`: it reports wrong record
lengths, totals that don't add up, record counts out of sequence and malformed fields.

## Cheque batches

On the batch, **Issue cheques**: the payments post as above and one cheque is numbered per
supplier, in cheque-number order. **Preview and print cheques** opens them in the cheque register.

## The cheque register

**Purchases → Cheque register** (`/o/<org>/purchases/cheques`) lists every cheque with its status:

- **Issued** — numbered, not printed yet; **Printed**; **Cleared** — the bank paid it;
- **Stale-dated** — issued or printed and not cleared after 180 days;
- **Void** — with the reason it was voided.

The status chips filter the list. On each cheque:

- **Preview** — the page as it prints (Letter, the cheque on top and two vouchers) at 100 %;
  **Print** prints it and marks it *Printed*. Print at actual size, on cheque stock, with an
  E-13B MICR font and magnetic toner on the print host.
- **Reprint** — the printer jammed or the cheque was spoiled: it is reprinted under the **next
  number** and the old cheque is voided ("Reprinted as …"). The payment itself stands.
- **Void** — a reason is required. The payments on the cheque are **reversed** (the journal is
  reversed and the bills owe again). A cleared cheque can't be voided.

Select cheques to **Print** them together or **Mark cleared** in one go. The **positive-pay** file
of the register (`GET /api/v1/o/<org>/cheques/positive-pay`) lists issued and voided cheques for
your bank's positive-pay service, in a generic CSV or your bank's layout.

## Cancelling a batch

**Cancel batch** (with a reason) voids its cheques and payments — posted ones are reversed — until
the batch is confirmed. Its EFT file creation number becomes free again.
