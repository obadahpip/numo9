# Year-end slips (T4, T4A, T5, RL-1)

After the last pay of the year, every employer issues information slips: a **T4** to each employee
(employment income and source deductions), a **T4A** to contractors and other people paid fees or
pensions, a **T5** to people paid dividends or interest, and — for employees in Québec — an
**RL-1** for Revenu Québec. Each slip type has a **Summary** with the totals. People › Payroll ›
**Year-end slips** (`/o/<organisation>/payroll/year-end`) prepares them, checks them, writes the
**CRA XML returns** and the copies for employees and recipients.

Numo9 prepares and validates the files; **you upload them to the CRA** with Internet File Transfer
(and the RL-1 data to Revenu Québec). Numo9 never files on your behalf.

## When they are due

The slips and Summaries are due on the **last day of February** after the tax year. When that day
is a Saturday or Sunday the deadline moves to the next business day — the 2026 slips are due
**Monday, March 1, 2027**.

- The owners, admins and payroll members get a reminder **30, 14, 7 and 1 days** before the due
  date and an overdue notice the day after (in the app, and by email when their notification
  preferences say so). Each reminder is sent once; nothing is sent once the XML returns are
  generated. The deadline also appears in the dashboard's deadlines widget.
- **More than 5 slips of a type must be filed over the Internet** (CRA rule). The hub shows the
  notice for each slip type past five slips.

## Before you start

| What | Where | Why |
|---|---|---|
| Transmitter details | Payroll settings › Year-end transmitter | The T619 transmittal names the transmitter number (`MM` + 6 digits, or your account number), whose returns you send, the filing language and the technical contact the CRA calls |
| Payroll program account (RP) | Settings › Tax registrations | The T4 and T4A returns are filed under it |
| T5 filer account (RZ) | Year-end hub, "T5 filer account (RZ)" | The T5 return is filed under your information-return account |
| Employees' SIN, address, province of employment | People › the employee's profile | Printed on the T4; a missing SIN is filed as `000000000` (CRA rule) and flagged |
| Box 45 (employer-offered dental benefits) | the T4 slip's fields | Required on every T4 since 2023 |
| T4A suppliers | Contacts › "payments to this contact are reported on T4A slips"; contractors in People | Fees paid to them go to box 048 |
| T5 worksheet | Year-end › T5 worksheet | Dividends and interest paid, each with a recipient and SIN / BN |

The **readiness cards** at the top of the hub check all of this: **Ready** ✓, **Review** ⚠ (you can
go on, but look at it), **Fix** ✕ (blocks generating the XML) and **Note** ℹ — each with a link to
the screen that fixes it. Colours are never the only sign: every state has its icon and its word.

## 1 · Prepare and review the slips

- **T4** slips: "Prepare slips from the year's records" adds up the posted payroll of the year
  (by pay date): one slip per employee **per province of employment** (an employee who moved from
  Ontario to Alberta gets two). Each earning, benefit and deduction goes to the box and code of its
  pay item type (group term life → 14 and code 40, union dues → 44…), CPP / CPP2 / QPP / EI / QPIP
  and income tax to 16 / 16A / 17 / 17A / 18 / 55 / 22 (Québec income tax goes on the RL-1), and
  boxes 24, 26 and 56 are the insurable / pensionable earnings up to the year's maximums. Box 29
  and box 45 you enter on the slip are kept when it is prepared again.
- **T4A** slips: "Prepare slips from the year's records" adds up the bill payments of the year to
  T4A suppliers and contractors, without GST/HST or PST, box 048 (or the box an expense account is
  mapped to: 020 commissions, 028 other income…).
- **T5** slips: from the T5 worksheet — eligible dividends (boxes 24 actual, 25 taxable, 26
  credit), other dividends (10, 11, 12) and interest (13), the gross-up and credit rates of the
  year.

The **review grid** has a tab per slip type with the main boxes of each slip, its status (Original,
Amended, Cancelled — with the CRA letter O / A / C) and what it still needs. The bottom row is the
**Summary**: computed from the slips, never typed. Use **Change…** to correct a box and **PDF** to
see the copy the employee gets. SINs and business numbers are always shown masked
(`*** *** 286`).

Before marking the year reviewed, two checks help (card **CPP and EI review**, and each T4's
chips): the **caps and consistency checks** — box 24 above the maximum insurable earnings, box 26
above the YMPE, contributions above the year's maximum or above the rate on the earnings, CPP on a
Québec slip — and a **PIER-style review**, which works out what each employee should have
contributed on the year's earnings (CPP, CPP2 or QPP, EI) and lists the **shortfalls**: the amount
the CRA would assess, the employee's part and the employer's (EI × 1.4). An over-deduction (often
an employee hired during the year) is shown too; the employee recovers it on their tax return.

The **T4 Summary** adds the slips (line 88 the number of slips), the employer's CPP, CPP2 and EI
from the year's payroll, the total deductions (line 80), the remittances paid for the year from
the remittance schedule (line 82) and the balance due (86) or overpayment (84).

When the slips are right, **Mark as reviewed**. To correct something after that, **Reopen** first.

## 2 · Generate and validate the XML

**Generate XML returns** writes one CRA return per slip type that has slips: the T619 transmittal,
the slips and the Summary (report type **O**, original). It stays disabled — with the reason
written next to it — until the slips are reviewed and every red **Fix** card is solved.

Each return is checked against the **CRA XML schema of the year** when it is installed (the CRA
publishes a new schema package every year; your administrator installs it). Problems are listed
in plain words, on the slip and box they concern — for example "T4 slip of Luc Tremblay — box 14
(Employment income): '52,000.00' is not a valid amount." While the year's schema isn't installed
the hub says so and the returns show **Not validated**: they can be downloaded but haven't been
checked.

Download each file (**Download T4-2026-O-N9000001.xml**) and upload it with the CRA's Internet File
Transfer. The file contains the full SINs, so only people allowed to see SINs can download it.

## 3 · Give the copies to employees and recipients

**All T4 copies (PDF)** prints one copy per page; each slip's **PDF** link gives one copy, in the
employee's language (English or French). Copies are Letter size, show every box with its name and
amount and the SIN **truncated** to its last three digits, as the CRA allows on the copies given to
individuals.

### Issue the slips to employees

Once the XML is generated, **Issue to employees** gives every employee their slips:

- each employee's **T4** (a contractor paid as a worker: their **T4A**) appears in their
  **self-service** (My pay › Tax slips) with its boxes and the PDF copy to download; Québec
  employees also see their **RL-1** amounts (Revenu Québec prescribes its own RL-1 forms, so there
  is no PDF of it here);
- each employee with an email address gets **one email** with their copies attached, in their
  language, from your organisation (your verified sending domain when you have one);
- an employee sees **only their own slips** — never a colleague's.

Issuing needs a generated year: generating locks the slips (the year can't be reopened or
rebuilt), so what employees receive is what you filed. Issue again after an amendment: only what
changed is issued and emailed ("Corrected tax slips"), the earlier copy is kept in the history, and
a slip cancelled after it was issued disappears from the employee's self-service. Issuing twice
sends nothing twice. The hub shows how many slips were issued and to how many employees.

## RL-1 for Québec employees

**RL-1 data for Revenu Québec (CSV)** lists every employee employed in Québec with their RL-1 boxes:
A employment income (including the boxes it contains — commissions M, other benefits L…), B QPP,
B-1 additional QPP, C EI, D RPP, E Québec income tax, F union dues, G QPP pensionable salary, H
QPIP, I QPIP insurable salary and the other boxes set on your pay items. The columns follow the
Revenu Québec layout; the file contains full SINs and needs the SIN permission.

## Corrections after filing (amended and cancelled slips)

Once the XML is generated a slip is never edited:

- **Change…** on a filed slip makes an **amended slip (A)** with the new amounts and a required
  reason; the original stays, read-only, in the slip's history.
- **Cancel slip…** makes a **cancelled slip (C)** (for a slip that should not exist); it is sent
  with the amounts it cancels, as the CRA asks.
- The year shows **Amended** and the hub offers **File the amended T4 return (n changes)**: a new
  XML return with report type **A** that holds only the amended and cancelled slips and the
  amended Summary. Upload it like the original.

The history of each slip lists the original, the amendments and the returns that carried each
one. Nothing is ever deleted (six-year retention). Every step is in the audit log ("Year-end XML
returns generated", "Slip amended after filing"…, filter **Year-end slips**).

## T4 Summary vs the general ledger

Sheets › Templates › **T4 Summary vs GL reconciliation** builds a working paper for the year: box 14
next to the wages expense account, and the deductions reported (employee and employer CPP, CPP2,
EI and income tax) next to the movement of the payroll liability accounts and the remittances paid
in the year. Both checks are 0 when the books tie with the slips. QPP, QPIP and Québec tax are on
the RL-1, not the T4 Summary.

## Permissions and plan

| Permission | Lets people |
|---|---|
| `payroll.yearend.view` | see the hub, slips, Summaries, returns and their validation, the copies |
| `payroll.yearend.manage` | prepare, change, amend and cancel slips, review / generate, issue to employees, write amended returns, the T5 worksheet and the transmitter settings |
| `payroll.sin.view` | download the XML returns and the RL-1 file (they contain full SINs) |

Year-end slips are part of the **Payroll** product (feature keys `payroll.yearend.read` /
`payroll.yearend.write`).

## For developers

- App `numo9.yearend`: models (`SlipYear`, `Slip`, `SlipSummary`, `SlipFiling`,
  `YearendReminder`…), builders (`t4` — N-08-T05, `t4a`, `t5_slips`, all in `hub.BUILDERS`),
  `t4_checks` (caps and consistency, figures from the editions), `pier` (expected vs deducted CPP /
  EI, shortfall report — `GET …/<year>/t4/review`), `summaries` (T4 / T4A / T5 Summaries), `xmlwriter` (CRA XML from `data/cra_xml_layout.json` — element names as data,
  to confirm against the installed schema), `filings`, `validation` + `manage.py validate_slips
  <year>`, `xsd` + `manage.py yearend_xsd <year> --install <zip>` (the official CRA package, see
  `numo9/yearend/xsd/<year>/README.md`), `amendments`, `rl1` (`data/rl1_layout.json`), `pdf`,
  `reminders` (job `numo9.yearend.daily`), `reconciliation` (Sheets template), `hub` / `api`
  (`/api/v1/o/<org>/payroll/year-end/<year>/…`), `issue` (N-08-T18: `issue(slip_year)`,
  `SlipIssue`, `POST …/<year>/issue`, email template `email/yearend_slips`; registered as the
  self-service slip source / PDF — `numo9.people.me_api.register_slip_source` /
  `register_slip_pdf`).
- Integration seams: `summaries.REMITTANCE_PROVIDERS` (registered by N-07:
  `remittances.summary.remitted_for_year` for the T4), `hub.BUILDERS`, the RL-1 statutory codes in
  `data/rl1_layout.json` and `t4.STATUTORY_BOXES` (N-04 engine codes).
- End-to-end fixture of tax year 2026 (N-08-T23): `backend/tests/yearend_fixture.py` — ten
  employees in Ontario, Québec and British Columbia (benefits, maximum crossings) paid by twelve
  monthly runs through the statutory engine, three contractors, three T5 recipients — and
  `tests/test_yearend_e2e_fixture.py` with the expected boxes, Summaries and XML documented.
- Data dictionary: [Year-end slips](../reference/data-dictionary.md#yearend).
