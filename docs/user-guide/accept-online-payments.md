# Accept online payments

Let your customers pay your invoices by card, Apple Pay / Google Pay or pre-authorized debit
(PAD) — straight into **your own Stripe account**. You are the merchant: the money, Stripe's fees,
refunds and disputes are yours, and Numo9 takes no fee
([ADR-0017](../adr/0017-stripe-connect-topology.md)). This page is for the organisation's owner or
admin (permission *payments.gateway.manage*); online payments are part of the **Accounting**
product.

## Connect Stripe (about 5 minutes)

1. Go to **Settings ▸ Online payments**. The steps at the top show where you are:
   **Connect → Verify → Choose methods**.
2. Select **Connect with Stripe**. Numo9 creates your Stripe account (an *Express* account) and
   opens Stripe's form right on the page. Have ready: your business number (BN), the business
   representative's date of birth, home address and ID, and the bank account Stripe pays out to.
   - The form doesn't load (a blocker, a strict network)? Use **Open Stripe's secure page
     instead** — you come back to the same page when you're done.
   - Already have a Stripe account? You can connect it instead (a *Standard* account, via
     Stripe's sign-in); Numo9 support switches it on for you.
3. **Verify** — Stripe checks the details. While it needs something, a box lists it in plain
   language ("Business representative's date of birth", "A bank account for payouts") with the
   date it's due by. Select **Finish setup** to complete it, or **Refresh status** after you've
   done it elsewhere.
4. When the status chip says **Active** (accepting payments, payouts enabled), **choose the
   methods** customers are offered:
   - **Cards** — Visa, Mastercard, American Express;
   - **Apple Pay / Google Pay** — on phones and browsers that support them (needs cards on);
   - **Pre-authorized debit (PAD)** — Canadian bank accounts; the payment shows as *pending*
     until it clears (usually 3–5 business days) and only then reduces what the customer owes.

On staging the chip **Test mode** is shown: no real money moves (Stripe's test card
4242 4242 4242 4242 works). Live keys exist only in production.

## Where the money goes in your books

When you connect, Numo9 sets up — once — the accounts your postings use. You can change them under
**Accounts** on the same page; changing them never rewrites journals already posted.

| Account | What it holds |
|---|---|
| **Stripe Clearing** (a bank account of type *Clearing*, 10xx) | Customer payments, from the moment they're paid until Stripe pays them out. A payment posts Dr Stripe Clearing / Cr Accounts receivable. |
| **Payment processing fees** (6040, an expense) | Stripe's fees, booked with each payout. |
| **Payouts arrive in** (your chequing account) | Stripe's payouts. Each payout posts Dr chequing (what reached the bank) / Dr Payment processing fees / Cr Stripe Clearing. |

So Stripe Clearing always equals what Stripe still owes you — 0.00 right after a payout that
included everything. When you import your bank statement, each Stripe payout deposit is
**suggested for matching** with its payout (same amount to the cent, up to 3 days apart); you
still confirm the match. If you have more than one chequing account, choose the payouts account
yourself — payouts that arrive before you do are kept and posted as soon as you choose.

## The Online payments card

The **Sales overview** shows an *Online payments* card read from Numo9's own records — it never
waits for Stripe, so it shows even when Stripe is slow:

| State | Means | Do |
|---|---|---|
| Not connected | Nothing set up yet | **Set up online payments** |
| Onboarding | Stripe needs something (shown) or is checking | **Finish setup** |
| Active | Last 30 days' volume, pending payout, failed payments, last update from Stripe | — |
| Restricted | Stripe paused payments or payouts until it gets information | **Fix in settings** — the owners and admins were also emailed |
| Unreachable | Numo9 couldn't reach Stripe at its last check (every 5 minutes); figures are from Numo9's records | Wait, or **Retry now**; quote the incident number to support |

## When Stripe restricts your account

Stripe may ask for more information later (a new document, a bank account for payouts). Numo9
shows it on the card and in Settings ▸ Online payments, and emails the owners and admins once.
Customers can't pay online until it's fixed. Select **Finish setup**, give Stripe what it asks
for, then **Refresh status**.

## Disconnect

**Settings ▸ Online payments ▸ Disconnect…**. Customers no longer see a Pay button. Disconnecting
is **refused while payments are still pending** (for example PAD payments that haven't cleared, or
payouts waiting to be booked) — the dialog says how many and how much; wait until they settle.
Otherwise type `DISCONNECT` to confirm. Your Stripe account stays yours, and payouts Stripe still
owes you are booked when they arrive. You can connect again later (a new Stripe account).

## Practices: get paid for your services

Practices connect their own Stripe account under **Practice ▸ Settings ▸ Payouts**, the same way,
so client organisations can buy the practice's services in their portal. Practices are free on
Numo9 and keep the whole service price; Stripe charges its own fees.
