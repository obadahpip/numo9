# Organisation admin guide

For the person who administers one organisation in Numo9 — usually its owner or an admin, or an
accountant from the practice that serves it. Everything here is under **Settings** (the gear in
the account menu, or *Organisation settings*). Each settings page also has a **Help** link that
opens the matching section of this guide.

!!! note "Who can change settings"
    Owners and admins can change settings. Accountants of the practice serving the organisation
    can too, as their practice role allows. Everyone else sees settings read-only or not at all.
    Every change is recorded in the audit log with who made it and the old and new values.

## Organisation details { #general }

**How do I change the organisation's name, address or fiscal year end?** Settings › *General*.

| Section | What to enter |
|---|---|
| Organisation | Display name (shown in Numo9), legal name (printed on statements and tax forms), industry, business structure |
| Mailing address | Street, city, province or territory, postal code (`A1A 1A1`) |
| Contact | Telephone, email, website |
| Fiscal year end | Month and day (31 December by default) |
| Time zone | Used for due dates, lock dates and scheduled jobs |

The base currency (CAD) is shown read-only: it can only change before anything is posted.

The default payment terms for sales and purchases are under Settings › *Payment terms*. Document
numbers (for example `INV-0001`) have a prefix and a next number per document type; a number is
given when the document is approved, so numbers have no gaps.

## Tax registrations { #registrations }

**Where do I enter the Business Number and GST/HST, payroll or QST numbers?** Settings › *Tax
registrations* — the one page for every statutory number:

| Registration | Example | Notes |
|---|---|---|
| Business Number (BN) | `123456782` | 9 digits with a check digit |
| GST/HST (RT), payroll (RP), corporate income tax (RC) program accounts | `123456782 RT 0001` | Must start with the BN registered for the same dates |
| Québec QST | `1234567890 TQ 0001` | Needed for organisations in Québec |
| BC PST, Saskatchewan PST, Manitoba RST | as issued | |

Enter each registration with its **effective from** date (and *to* date when it closed) and its
status (applied for, registered, closed). Spaces and dashes are accepted as you type. Each row has
a *History* drawer showing every change.

GST/HST filing frequency and the switch between monthly, quarterly and annual filing are in the
tax settings: see [Changing your GST/HST filing frequency](../user-guide/changing-filing-frequency.md).

## Lock dates { #lock-dates }

**How do I stop changes to a closed period?** Settings › *Lock dates*. Numo9 locks each module
separately, at two levels:

| Level | Stops changes dated on or before the date by |
|---|---|
| Everyone except advisers | The organisation's own people; the practice's accountants can still adjust |
| Everyone | Everyone, advisers included |

Modules: general ledger, sales (AR), purchases (AP), bank, payroll, sales tax. Typical use: lock
*Everyone except advisers* at the end of each month once reconciled, and lock *Everyone* at the
year end once the accountant has finished.

1. Choose the cell (module × level).
2. Pick the date. The dialog shows the **impact**: how many unposted records are dated on or
   before it and would stay blocked.
3. Save. The other owners and admins are notified.

!!! warning "Moving a lock back reopens closed periods"
    Setting an earlier date or removing a lock needs a reason, which is kept in the history.
    The *Everyone* date can never be later than the *Everyone except advisers* date of the same
    module.

When a GST/HST or QST return is filed, Numo9 moves the sales-tax lock to the period's end by
itself, so a filed return never changes. More: [Closing periods and the fiscal year](../user-guide/period-close-and-year-end.md).

## Users, roles and approval limits { #users-roles }

**How do I invite someone?** Settings › *Users and roles* › *Invite a user*: their email and their
main role. The invitation expires if it isn't accepted; pending invitations are listed under the
table.

**How do I change what someone can do?** In the same table choose *Give a role*:

- a person has **one main role** (owner, admin, accountant-level roles, payroll, purchasing,
  standard user…); giving another main role replaces it;
- **custom roles** add permissions on top; create them in the *Roles* tab (start from a copy of a
  system role, tick the permissions, save);
- practice staff get access through the practice's role — shown as "Through *Practice*
  (Accountant)" — and are managed by the practice, not here.

You can never give more than you hold yourself, and the last owner can't be removed.

**How do I set approval limits?** *Users and roles* › *Approval limits*: a maximum amount per
person (or per role) for each document type — manual journals, bills, purchase orders, pay runs.

| Rule | Effect |
|---|---|
| No limit set | The person can't approve that document type at all — owners included |
| A personal limit and a role limit | The lower one applies |
| Amount above the limit | Approval is refused and Numo9 names who can approve it |

Where segregation of duties applies (bills, purchase orders, pay runs, tax filings) the person who
created a document can't also approve it; Numo9 says so and names who can.

**Why can't someone do something?** When a button is missing or refused, the person can open
*Why can't I?*: it names the permission that's missing and lets them ask an admin for access.

## Sending emails from your own domain { #email-domain }

**How do I send invoices from `invoices@yourcompany.ca`?** Settings › *Email domain*.

1. Enter your domain and the sender name (the part before the `@`).
2. Numo9 shows four DNS records to add at your domain host: SPF, DKIM, DMARC and a return-path
   record. Copy each one exactly.
3. Choose *Verify now* after adding them (DNS can take up to a few hours). Each record shows OK,
   missing or wrong; Numo9 also checks by itself every 15 minutes for two weeks and then daily.
4. When all four are OK the domain is **verified** and emails go out from your address.

Until then emails go out as "*Your organisation* via Numo9" and replies still reach your email
address. Public mailbox domains (Gmail, Outlook…) can't be used.

## Notifications { #notifications }

Settings › *Notifications*: which events reach each person in the app and by email. Some
messages are mandatory (security, billing, read-only notices) and can't be turned off.

## Subscription { #subscription }

**How do I change the package or the payment method?** Settings › *Subscription* — visible to
the owner only.

- **Package card** — the current package, its status, the next charge, the payment method
  (*Update payment method* opens the payment provider's secure page; card and bank details never
  reach Numo9).
- **Change package** — an upgrade applies at once and shows exactly what is charged today; a
  downgrade applies at the end of the paid period.
- **Numo9 invoices** — every invoice with its PDF.
- **Cancel subscription** — access continues until the end of the paid period, then the
  organisation is read-only. A full export (spreadsheets, the ledger and your documents) is
  prepared at once; download it from *Your data*.

!!! warning "After cancellation"
    A cancelled organisation can still be read and exported, but nothing can be added or changed
    until a package is chosen again.

During the free trial a chip in the header shows the days left; when the trial ends unpaid the
organisation becomes read-only (nothing is deleted) until a package is chosen.

## Numo9 apps { #numo9-apps }

**How do I add Numo9 Bank (or another Numo9 app)?** Settings › *Numo9 apps* — owners and admins
install and remove apps; everyone else, your accountant included, can see what is installed. Every
app here is built and run by Numo9: there are no third-party apps and no advertising.

Each tile says where the app stands: *Installed*, *Included in your package*, *Add-on — CAD
x/month*, *Coming soon* (not installable yet — tell us what you need) or *Not available* with the
reason and what to do.

1. Open the app (shortcut **I** installs). The page lists exactly what the app can read and what it
   can change (marked *write*) and what it does to your bill.
2. *Install* → tick "I allow … to do the things listed above" → *Install app* (or Ctrl+Enter).
   Your consent is recorded with your name and the time. Installing isn't possible while the
   subscription is read-only or waiting for a payment.
3. When a new version asks for more, a banner says "*App* needs one new permission": *Review* →
   *Approve*. Until you approve, the app keeps working with what you allowed before.

**Activity** on the app's page lists its calls to Numo9 and its webhook deliveries. When its last
attempts fail the health turns red with what to do, and owners and admins get a notification.

**Switch off** stops the app for this organisation at once (its calls are refused, nothing is
lost); *Turn back on* restores it. **Uninstall** (shortcut **U**) stops its access, syncing and
webhooks immediately — everything it already created (for example imported statement lines)
stays in your books.

## Other settings

| Page | What |
|---|---|
| Currencies | Foreign currencies used and how exchange rates are obtained — [Currencies and exchange rates](../user-guide/currencies-and-exchange-rates.md) |
| Tax codes, Tax | Sales-tax codes and settings |
| Payments | Online payments for your invoices — [Accept online payments](../user-guide/accept-online-payments.md) |
| Tax-payment route | How tax payments to the CRA and Revenu Québec are made — [Pay your taxes from Numo9](../user-guide/pay-your-taxes.md) |
| Formulas | Approved calculation formulas used in Sheets and reports |
| Package features | What your package includes, and what other packages add |
| Developers | API keys, OAuth apps and webhooks — [Public API reference](../api/reference.md) |
| Audit log | Every change in the organisation, with who, when and the old and new values |
