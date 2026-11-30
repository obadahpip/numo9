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

!!! note "Approving foreign-currency documents"
    Approving (posting) invoices and bills in a currency other than the base currency arrives with
    foreign-currency posting and exchange gains and losses. Until then Numo9 refuses to approve
    them — it never posts foreign amounts to the ledger unconverted. Change the document's
    currency to the base currency to approve it now.

## Who can do what

- **See currencies and rates** — `accounting.currencies.view` (owners, admins, accountants,
  reviewers, read-only staff…).
- **Turn currencies on and off, enter rates, change the base currency** —
  `accounting.currencies.manage`.
