# Collect by pre-authorised debit

With online payments on ([Accept online payments](accept-online-payments.md)), a customer can
authorise you once to collect their invoices automatically — by **pre-authorised debit (PAD)**
from a Canadian bank account, or from a saved **card**. Numo9 then charges each approved invoice
that has **Collect automatically** on, through the same path as an online payment
([Get paid online](get-paid-online.md)): the payment is recorded, allocated to the invoice and a
receipt is emailed. This is typical for [recurring invoices](recurring-invoices.md). It is part of
the **Accounting** product.

## 1. Before you start

- In **Settings ▸ Payments**, turn on **Pre-authorized debit (PAD)** (and/or **Cards**) in the
  payment methods. PAD needs Stripe to have enabled it on your account.
- The customer needs a person marked "include in emails" on the contact, to receive the setup link.

## 2. Ask the customer to authorise

1. Open the contact, **Statements** tab, **Payment method on file**.
2. Select **Send setup link**. The customer's billing people receive an email ("Set up automatic
   payments") in their language. Or select **Get setup link to copy** to send it yourself — the link
   is shown once.
3. The link works for **14 days**. Sending a new one stops the previous one.

The customer opens the link (no account needed), chooses **Bank account (PAD)** or **Card** and
authorises in Stripe's form. For PAD, Stripe shows the Canadian PAD agreement and verifies the
account either instantly (bank sign-in) or with two **micro-deposits**: then the method shows
**Verification pending** until the customer confirms the amounts (1–2 business days).

When it's done, the panel shows **Active** with the bank (or card brand) and the last 4 digits. A
new authorisation for the same method replaces the old one.

!!! note "What Numo9 keeps"
    Bank account, transit and institution numbers and card numbers go to Stripe only. Numo9 keeps
    Stripe's references, the status, the last 4 digits and the bank name or card brand. See the
    [threat model](../security/threat-model.md#pre-authorized-debit-mandates-and-saved-cards-p-04-t11-review).

## 3. Turn on "Collect automatically"

The setting is off by default. Turn it on where it fits; the most specific level wins:

| Level | Where | Typical use |
|---|---|---|
| Invoice | Invoice ▸ **Online payments** ▸ **Collect automatically** | One invoice |
| Recurring invoice | Recurring invoice editor, beside the preview | Every invoice it generates |
| Contact | Contact ▸ **Statements** ▸ **Payment method on file** | All of a customer's invoices |
| Organisation | **Settings ▸ Payments** ▸ **Collect invoices automatically…** | Everyone with a method on file |

Each switch says where its value comes from ("From the recurring invoice: on."); **Use the inherited
setting** removes a level's own choice.

## 4. What happens when an invoice is approved

- Numo9 charges the invoice's **current balance** on the method on file (PAD is used when the
  customer has both). It happens right after approval and, as a safety net, on the hourly check.
- **At most one charge per invoice version per day**, however many times the check runs — even
  after a server restart.
- A **card** usually succeeds at once. A **PAD debit** shows **Debit pending** for 3–5 business
  days: the amount due isn't reduced until the bank confirms it.
- When it succeeds the payment is recorded against the invoice (Stripe Clearing / accounts
  receivable) and the customer gets a receipt.
- Nothing is charged when the invoice is already paid or voided, when the setting was turned off, or
  when no active method is on file.

## 5. When a charge fails

A card declined, or a debit returned by the bank (insufficient funds, closed account…):

- Numo9 tries again after **3 days**, up to **2 retries** (change both in **Settings ▸ Payments**:
  *Retries after a failed debit*, *Days between retries*).
- After each failure your owners and admins get a notification, and the customer gets an email with
  the reason and the next date.
- After the last retry Numo9 stops, and the customer's email carries the invoice's pay link so they
  can pay another way. The contact panel lists the collection as stopped with the last failure.

## 6. Cancelling and removing

- **The customer cancels** the PAD agreement (with their bank or Stripe): the method becomes
  **Revoked**, automatic collection is turned off for that customer and you're notified. Send a new
  setup link to resume.
- **You remove it**: **Remove** in the panel detaches it at Stripe; with no other active method,
  automatic collection is turned off for the customer.

Every setting change, setup link, removal and revocation is recorded in the audit log.
