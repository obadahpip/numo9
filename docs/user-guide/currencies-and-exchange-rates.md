# Currencies and exchange rates

Multi-currency is part of the **Accounting** product: every package with Accounting can invoice,
bill and bank in foreign currencies — there is no extra plan to buy.

## The base currency

Your books are kept in one **base currency** — CAD for almost every organisation. You find it on
**Settings → Currencies**.

- Until the first journal is posted (an approved invoice, a bill, a bank transaction, a manual
  journal…), people who may manage currencies can change it with **Change base currency**.
- Once something has been posted, the base currency is **locked**: the page says when the first
  journal was posted. Changing it would re-denominate every amount already in the ledger. Foreign
  currencies can still be turned on at any time.

## Turning on a foreign currency

On **Settings → Currencies**, type the code or the name in **Currency to turn on** (for example
*USD* or *euro*) and choose **Turn on**. The currency is listed with its **latest rate**, e.g.
*1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026)*.

Turning a currency off (the switch in its row) keeps its rates; documents already in that
currency are not changed.

## Where rates come from

Every business day after 16:30 (Eastern), Numo9 reads the **Bank of Canada** daily rates and keeps
them. A document uses the rate of **its own date**:

1. **your rate for that day**, if you entered one (see below);
2. otherwise the **Bank of Canada** rate of that day;
3. on a weekend or a holiday — or before the evening's rates arrive — the rate of the **prior
   business day**. The document header says so: *(Bank of Canada, Oct 30, 2026 — prior business
   day)*.

If no rate is known for the date or the 10 days before (a currency the Bank of Canada doesn't
publish), the header asks you to **enter the rate to use**.

If the Bank of Canada can't be reached, Numo9 tries again during the evening; your work is never
blocked — documents fall back to the prior business day, and you can enter a rate yourself.

## Entering your own rate for a day

Your bank may have used another rate (the rate on the bank statement, a rate agreed with a
customer). On **Settings → Currencies**, choose **Rates** next to the currency, then **Enter a
rate**:

- the **date**, the **rate** (*1 USD = ? CAD* — type *1.36* or *1,36*) and a **reason**, which is
  required ("Rate on the bank statement");
- every document dated that day uses your rate instead of the Bank of Canada rate;
- the change is in the **audit log** with the rate it replaced and your reason.

The **rate history** shows the Bank of Canada rate and the rate used day by day — as a chart and as
a table; days with your own rate are marked **Entered**. **Remove** (with a reason) sends that day
back to the Bank of Canada rate.

You can also choose **Change** on the rate line of a foreign-currency invoice or bill to enter the
rate for the document's date.

## Customers and suppliers in another currency

A contact has a **currency** (on the contact's details). A new invoice for a customer — or a bill
for a supplier — whose currency is turned on starts in that currency; you can still choose another
one that is turned on. A currency that isn't turned on falls back to the base currency.

## Invoices, bills and credit notes in a foreign currency

A document in a foreign currency keeps its own amounts (what the customer sees) and posts to your
books **converted at its rate** — the rate of its date, or the rate you type on the document
(**Change** on the rate line). The rate is kept with the document when it is approved.

- Each line and each tax is converted at that rate; GST/HST is reported in CAD at the rate of the
  document date.
- The receivable (or payable) is the converted **total**; when the converted lines don't add up
  to it by a cent, the cent goes to the **Rounding** account.
- A document whose date has no known rate can't be approved until you enter one.
- The PDF shows foreign amounts with their code: **USD 1,000.00**.

## Payments and exchange gains or losses

When a foreign invoice is paid, the money is worth a different amount of CAD than the invoice was
booked at — the difference is a **realised exchange gain or loss**, posted with the payment to
*Foreign exchange gain or loss*:

- **Partial payments** each relieve their share at the invoice's rate; the payment that settles
  the invoice takes whatever is left, so nothing stays on accounts receivable.
- An **overpayment** stays as a customer credit in the same currency; applying it later, or
  applying a credit note, realises its own difference.
- Removing an allocation (or deleting the payment) takes its gain or loss back out.
- **USD invoice paid into a CAD account**: the payment is recorded in USD with the CAD that
  arrived in the account. It goes through the *USD exchange clearing* account, which is back at
  zero right after; the payment's rate is what your bank gave you.
- Bills work the same way on accounts payable.
- **Revising** a paid foreign invoice keeps the gains and losses already realised; if the new
  total is below what was paid, the excess becomes a customer credit.

## Foreign-currency bank accounts

A bank account can hold another currency (choose it when you add the account). Its balance shows
in that currency with the CAD equivalent below it (*$1,368.40 CAD in the ledger*). Money spent or
received in it is entered in its currency and converted at the rate of the day.

## Revaluing at a period end

Open foreign balances are booked at the rates of their documents. To show them at a period-end
rate, choose **Revalue foreign balances** on **Settings → Currencies**:

1. pick the date (the last day of the previous month is suggested);
2. **Preview** lists every open receivable, payable and foreign bank balance: the balance in its
   currency, what it's booked at, the rate, what it's worth that day and the **unrealised gain or
   loss**;
3. **Post revaluation** posts exactly that as an *adjusting* journal, which **reverses itself on
   the first day of the next period** — the real gain or loss is recognised only when the money
   moves. A date can be revalued once.

## Showing the currency code on documents

**Always show the currency code** (Settings → Currencies, *On documents*) prints every amount
with its code, CAD included (**CAD 1,000.00**). Documents in another currency always show it.

## Reports

- **Foreign exchange gain or loss** — realised and unrealised gains and losses for a period,
  journal by journal.
- **Aged receivables / payables** — type a **Currency** (*USD*) to see that currency's documents
  in that currency; leave it empty to see everything in CAD.

## Who can do what

- **See currencies and rates** — `accounting.currencies.view` (owners, admins, accountants,
  reviewers, read-only staff…).
- **Turn currencies on and off, enter rates, change the base currency, the currency-code option**
  — `accounting.currencies.manage`.
- **Post a revaluation** — `accounting.journals.post`.
