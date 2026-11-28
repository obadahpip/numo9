# Receiving payments

When a customer pays you — a cheque, an e-transfer, a deposit — record it as a **payment
received** and allocate it to the invoices it pays. Numo9 posts it to the bank account it went
into, takes it off what the customer owes, and keeps anything left over as a **customer credit**
you can use on a later invoice or refund.

## Receive payment

Open **Sales → Payments received** (`/o/<org>/sales/payments`) and choose **Receive payment**.

- **Customer** — who paid you. The table below lists the customer's invoices that still owe
  money, **oldest due first**, with what each one still owes (its current revision, after earlier
  payments and credit notes).
- **Date received** — the day the money arrived.
- **Amount received** — what the customer paid.
- **Deposited into** — the bank account the money went into (chosen for you when you have only
  one).
- **Reference** — the cheque number, the e-transfer reference… It shows on the payment and helps
  you match the bank statement.

### The allocation table

As you type the amount, Numo9 **auto-allocates** it: the oldest due invoice is paid first, then the
next, until the money runs out. You can change any amount — pay a newer invoice first, pay part of
an invoice — and **Auto-allocate** puts the oldest-due-first plan back. **Clear amounts** empties
the table (the whole payment becomes a credit).

Under the table, **Allocated** is what the invoices take and **Unallocated** is what is left of the
payment. Before anything is saved, Numo9 stops you when:

- an invoice gets more than it owes (*INV-0101 owes only $113.00*);
- the invoices add up to more than the payment.

If the payment is dated before an invoice it pays, you see a warning: verify the date — Numo9 still
lets you record it.

### Overpayments and prepayments

When the payment is more than the invoices it pays, the notice says so in plain words: *Maple
Dental paid $48.00 more than the invoices it pays. Numo9 keeps $48.00 as a credit for Maple
Dental.* That is an **overpayment** credit. A payment that pays no invoice at all (the customer paid
before you invoiced) is kept whole as a **prepayment** credit.

When the customer already has unused credit, a notice tells you how much, with **Apply credit** to
use it instead of recording new money.

### What Record payment posts

**Record payment** posts one journal on the date received:

| Account | Debit | Credit |
|---|---|---|
| The bank account it was deposited into | the amount received | |
| Accounts receivable — the customer, one line per invoice | | each invoice's allocation |
| Accounts receivable — the customer's credit | | what is left over |

So what the customer owes goes down by exactly the payment. A customer credit is a credit balance
of the customer on Accounts receivable, not a separate liability account.

The **bank** lock date and the **accounts receivable** lock date both apply: a payment dated on or
before either is refused, and the message names the lock.

An invoice that the payment covers in full becomes **Paid**; one it covers in part becomes
**Partially paid**. A void invoice can't be paid.

## Record payment from an invoice

A posted invoice that still owes money shows what is owed and **Record payment**. It opens Receive
payment **prefilled**: the customer, the amount the invoice still owes and the allocation to that
invoice only. Change the amount if the customer paid part of it, or allocate the rest to other
invoices.

## One payment

Open a payment from the list to see its customer, date, bank account, amount, the invoices it was
allocated to (removed allocations stay listed, marked *Removed*), what it kept as a credit and
**View journal**.

### Deleting a payment

A recorded payment is never erased: **Delete payment** (with a reason) **voids** it. Its
allocations are removed, so the invoices owe the money again; the credit it left is withdrawn; and
its journal is reversed on the payment's date (the lock dates apply). Numo9 refuses when:

- the payment is **reconciled** with a bank statement line — the message names the statement line
  and the reconciliation: unreconcile it first in Banking, then delete the payment;
- the credit it left was already applied to an invoice or refunded — remove that first.

## Customer credits

Open **Sales → Customer credits** (`/o/<org>/sales/customer-credits`, or **Customer credits** on
the payments list). Each credit shows the customer, where it came from (**Overpayment**,
**Prepayment** or **Revised invoice** — a revision that lowered an invoice below what was paid), its
date, its amount and what it has **left**. **Show** lists the credits with credit left (the
default), those used up, or all; **Credit left** is the total.

### Applying a credit to invoices

**Apply to invoices** opens the customer's invoices that owe money, oldest due first. Type how much
of the credit goes to each — you can split one credit over several invoices — and choose **Apply
credit**. Each invoice gets no more than it owes, and the total no more than the credit has left;
all the amounts are applied together or none is. The invoices then owe that much less (and become
Partially paid or Paid). Applying a credit posts nothing new: the money already reduced Accounts
receivable when it was received.

### Refunding a credit

**Refund** records money you paid back to the customer: **Paid from** (the bank account), the
date, the amount (what is left, by default, never more) and a reference. It posts **debit Accounts
receivable** (the customer's credit) and **credit the bank account**, and the bank and accounts
receivable lock dates apply. A refund that would take the bank account below zero follows your
[negative cash](negative-cash.md) policy.

## Who can do what

| Permission | Lets you |
|---|---|
| `sales.payments.view` | See payments received and customer credits |
| `sales.payments.write` | Record payments, allocate them and apply customer credits |
| `sales.payments.delete` | Delete (void) payments and refund customer credits |

The *Sales* role has all three; *Reviewer* and *Read-only staff* can only see. The screens are part
of the **Payments received** feature of your package.

## For developers

The API is under `/api/v1/o/<org>/`: `payments-received` (list, record), `payments-received/
open-invoices?customer=&amount=` (the allocation table, with `suggested` per invoice and the
customer's `credit_available`), `payments-received/<id>` (`DELETE` with a `reason` voids it),
`…/allocate`, `…/unallocate`, `…/reallocate`; `credits`, `credits/<id>`, `credits/<id>/invoices`,
`credits/<id>/apply`, `credits/<id>/refund`. The schema is in the OpenAPI document.
