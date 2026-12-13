# CRA tables and rates update (quarterly warranty updates)

Payroll constants (CPP, CPP2, EI, federal and provincial tax tables), sales-tax rates and
corporate tax rates change on dates set by the CRA, Revenu Québec and the provinces — mostly on
1 January and 1 July. Numo9 keeps them as **versioned data** with effective dates
([ADR-0015](../adr/0015-payroll-constants-as-versioned-data.md)); an update is a data change, not
a code release.

## Calendar { #calendar }

The dated 12-month plan, with what changes on each date, is the
[Statutory calendar](statutory-calendar.md) (`manage.py statutory_calendar`); each event opens a
*statutory update* ticket when its preparation starts.

| When | Check |
|---|---|
| Early December | January payroll edition (CRA T4127 and the provinces' tables), CPP/EI maximums, sales-tax rate changes on 1 January |
| Early June | July payroll edition (T4127 July changes) |
| Each quarter (warranty) | Any mid-year change announced in the period: provincial budgets, sales-tax rates, corporate small-business rates or limits |

## Payroll edition { #payroll }

1. Fill the edition template from the official publication
   ([Payroll edition template](../payroll/edition-template.md)); a second person checks the values.
2. Load on **staging** first: `python manage.py load_payroll_edition <file> --dry-run`, then
   upload it in Console › *CRA payroll tables*; review the differences against the edition in force.
3. Run the payroll fixtures against the new edition (`payroll_fixture_runner`) and compare with
   the CRA's PDOC for the sample cases ([PDOC capture](../payroll/pdoc-capture.md)).
4. In production: upload, review the diff, **activate** with the effective date (the uploader
   can't be the activator). Exactly one edition is in force per day; pay runs pick it by pay date.
5. Tell the practices (release note): which edition, from which pay date.

## Sales-tax and corporate tax rates { #rates }

- Sales tax: add the new effective-dated rate to the tax component; never edit a rate already in
  use (documents dated earlier keep it). Verify with an invoice dated on each side of the change.
- Corporate tax: Console › *Corporate tax rates* — add the new rate with its start date
  (proposals are approved by a second person).

## Statutory edition diff { #statutory-diff }

Before any load, gather the quarter's changes in one **statutory edition** file and print what it
changes against the data in force on its effective date — the diff the client confirms
(Agreement 9.1(c)):

```bash
python manage.py statutory_diff --edition data/2027-Q1/edition.json          # human-readable
python manage.py statutory_diff --edition data/2027-Q1/edition.json --json   # for the ticket
```

```json
{
  "edition": "2027-Q1",
  "effective": "2027-01-01",
  "source": "CRA T4127 January 2027; GST/HST notices of Q4 2026",
  "payroll": "t4127-2027-01.json",
  "tax_components": [{"key": "hst_ns", "rate": "14"}],
  "cca_classes": [{"class_no": "8", "rate": "20", "method": "db"}],
  "corporate_rates": [{"jurisdiction": "ON", "rate_type": "small_business", "rate": "3.2"}]
}
```

Every section is optional; `payroll` is an N-12 edition file next to it. The output lists each
changed, added or removed value; paste it into the *Statutory data update* issue. The command
writes nothing.

## Record { #record }

Note each update (source publication, effective date, who loaded, who activated) in the warranty
log for the client.
