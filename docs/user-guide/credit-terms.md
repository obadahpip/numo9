# Credit terms and late interest

Credit terms cost money both ways: an early-payment discount you take or miss, and late interest
you charge customers or suppliers charge you. Numo9 keeps the terms in one place (the payment terms
list), charges late interest with a preview first, records supplier interest without counting it
twice, and shows what each choice costs.

Late interest, supplier interest and the Credit terms & interest screen are part of the **Finance**
product. Early-payment discounts themselves are part of Accounting — see
[Early-payment discounts](early-payment-discounts.md).

## Setting up the terms

**Settings › Payment terms** lists the organisation's terms with a one-line summary of each.
Open a term (or **Add payment term**) to edit:

- **Name** in English and French;
- **Due date** — days after the document date, days after the end of the month, a day of the
  following month or a day of the current month;
- **Early-payment discount** — the percent, the window (days), whether it is a percent of the total
  with tax or of the amount before tax, and whether it also reduces the sales tax;
- **Late interest** — the **rate** in percent **per month** or **per year**, **simple** or
  **compound**, a **grace period** (days after the due date) and a **minimum charge** (in the
  invoice's currency). A rate of 0 charges nothing.

The **summary** beside the form updates as you type, in English and French — it is what customers
and suppliers read:

> 2 % off if paid within 10 days, otherwise due in 30 days; 1.5 % per month interest after
> 15 days' grace

A rate above 100 % a year is refused (a monthly rate counts × 12: 1.5 % a month is 18 % a year).
Terms are archived, never deleted: documents keep the term they were issued with.

## How late interest is calculated

- On the **overdue balance, day by day**: a partial payment, a credit note or a discount lowers the
  balance from its date.
- **Actual/365** day count; a monthly rate is 12 × the rate a year. **Compound** interest adds the
  interest monthly (for a monthly rate) or yearly (for a yearly rate).
- Nothing is charged until the **grace period** has passed; then interest runs **from the due
  date** to the run date, and **stops at payment**.
- A charge below the **minimum** is raised to it.
- **Never charged** on a disputed invoice, for a customer who opted out of reminders, or on an
  interest invoice (no interest on interest). Interest is in the **invoice's currency**.

Example: 1,000.00 overdue 45 days at 1.5 % a month with 15 days' grace →
1,000.00 × 18 % × 45 ÷ 365 = **22.19**.

An overdue invoice shows the interest accrued so far and not yet charged — **Interest accrued:
$22.19** — with the days, the overdue balance and the rate.

## Charging interest: the interest run

**Finance › Credit terms & interest › Run interest…**

1. Choose the date to **charge interest up to** (the last day of last month by default) and, if you
   want to review them first, **create the invoices as drafts**.
2. **Preview** — nothing is written. You see one row per customer and currency with each overdue
   invoice: days, overdue balance, rate, period charged and interest (the minimum is noted), the
   invoices **not charged** and why, and the posting: **Dr Accounts receivable / Cr the interest
   income account**.
3. **Create** — Numo9 recalculates and, in one step, creates one ordinary invoice per customer and
   currency, dated the run date and due the same day, a line per overdue invoice. If a payment was
   recorded since the preview the totals differ and you are asked to preview again.

Interest invoices carry the tax code **Exempt — financial service** by default (interest on an
overdue account is an exempt financial supply for GST/HST and QST); your accountant can choose
another code. They are ordinary invoices: send, revise or credit them like any other. The days
charged are recorded, so the next run starts where this one ended and the same days are never
charged twice.

**Automatic run** — when the organisation's Finance settings have the monthly interest run turned
on (an administrator setting; there is no switch on the screen yet), the run happens by itself on
the 1st of each month, up to the last day of the month before, and creates posted invoices.

## Supplier interest

Interest a supplier charges you is recorded as a **bill to that supplier**, posted **Dr Interest
expense / Cr Accounts payable** (exempt tax code: no input tax credit). Two ways in:

- **From the supplier's statement** — an interest line the statement reconciliation left unmatched;
  a line that matches one of your bills is already in the books and is refused, and a line is
  recorded once;
- **Accrued per the supplier's terms** — interest on each overdue bill computed like customer
  interest; preview first, then one bill per supplier and currency.

Flag it **not deductible** when it is a penalty: it posts to the **penalty** account and is listed
for the tax-book adjustment. On a bill you enter yourself, tick **Interest included** on the line
that carries the supplier's interest: Numo9 then doesn't accrue that supplier's interest again for
the same period.

## Pay now or later

A bill whose discount window is still open shows **Pay now or later?**:

- **Pay by** the discount date — the amount to pay and the saving;
- **Pay on the due date** — the full amount and the days of credit you gain;
- **Cost of waiting: 37.24 % a year** — the effective annual cost of not taking the discount;
- **Pay … now** opens the batch builder on the bill; **Schedule for …** opens it dated on the due
  date.

The cost of waiting uses the formula
**(d ÷ (1 − d)) × (365 ÷ (N − D))** — d the discount (2 % = 0.02), N the days until the bill is
due, D the days of the discount window. For 2/10 net 30: 0.02 ÷ 0.98 × 365 ÷ 20 = **37.24 %**.
If you can borrow for less than that, paying early is cheaper.

The formula lives in the **Formula Registry** as `finance.cost_of_forgoing_discount`, labelled
*Numo9 default — replace with client formula*. When your firm approves its own version (a new
version, approved by a second person), the banner uses it and says *formula version n* instead of
*Numo9 default formula*.

After the window, the bill shows **Discount captured — $22.60 taken on …** (the payment posted it)
or **Discount window closed on … — $22.60 missed**.

## The Credit terms & interest screen

**Finance › Credit terms & interest** has four tabs for a period (this quarter to date by default):

| Tab | Shows |
|---|---|
| Discounts captured | Discounts taken by posted payments, by supplier, customer or month |
| Discounts missed | Discounts offered and not taken (the window passed) |
| Interest charged | Interest invoices to customers, per customer |
| Interest received | Supplier interest, per supplier, and how much is not deductible |

Each tab has its totals and a **GL tie-out**: the figures against the discount, interest income or
interest expense and penalty accounts in the ledger — **difference 0.00** when the books hold
exactly these amounts (a manual journal to one of those accounts shows as a difference).
**Export CSV / XLSX** downloads the tab as shown.

Discounts are posted **once**, by the payment (see
[Early-payment discounts](early-payment-discounts.md)); this screen only reports them.

## Where it posts

**Finance › Finance settings › Credit terms accounts** maps five accounts; empty means the chart's
default:

| Role | Default | Used by |
|---|---|---|
| Discount received (bills) | Purchase discounts received | Bill payments inside the window |
| Discount allowed (invoices) | Sales discounts given | Customer payments inside the window |
| Interest income | Interest income | Interest invoices |
| Interest expense | Interest expense | Supplier interest |
| Penalties (not deductible) | Interest expense | Supplier interest flagged not deductible |

Each account must be of the right type (revenue for income, expense for interest and penalties),
and interest can never post to a discount account. Every change is in the audit log.

## Permissions

- **See credit-terms interest and discounts** — the screen, previews and the accounts.
- **Run late interest, record supplier interest and change the credit-terms accounts** — anything
  that posts.
- Payment terms are edited with the contacts permission (*Add, edit, archive and merge contacts*).
