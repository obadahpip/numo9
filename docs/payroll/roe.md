# Record of Employment (ROE) — blocks, reason codes and lookback as data (N-09)

The Record of Employment tells Service Canada why a worker's insurable earnings stopped, and what
they earned and worked before. Employment Insurance (EI) uses it to decide a claim. Numo9 prepares
the ROE data from payroll history and exports it for **ROE Web** (Service Canada's online service;
bulk upload as XML). Numo9 does **not** file the ROE itself: the employer, or the practice acting for
it, submits it in ROE Web and records the serial number Service Canada gives it.

This page lists what an ROE holds, block by block, the reason codes and the pay-period rules, as
the data model of `numo9.roe` (N-09-T02) and the seed file
`backend/numo9/roe/data/roe_reference.json` read by it. Rules marked
**confirm with Service Canada ROE Web guide** are GMA's understanding and must be confirmed before
the ROE export (N-09-T06) goes to production — the ROE Web layout and codes change from time to
time, which is why they are data, not code.

Sources: Service Canada, *ROE Web user requirements — Appendix A* (field rules, pay-period table,
recall codes) and *ROE Secure Automated Transfer (ROE SAT) user guide* (reason codes, block 17 and
block 19 codes), canada.ca, read December 2026. The block names are Service Canada's; the
microcopy shown to users is Numo9's own.

## When an ROE is needed and when it is due

| Rule | Value | Status |
|---|---|---|
| Interruption of earnings | The worker has, or will have, **7 consecutive calendar days** with no work and no insurable earnings from this employer (termination, layoff, unpaid leave…) | Phase plan rule; confirm with Service Canada ROE Web guide |
| Interruption for illness, injury, quarantine, pregnancy, parental or caregiving leave | Also when the worker's earnings fall **below 60 %** of regular weekly earnings for one of these reasons | Confirm with Service Canada ROE Web guide |
| Due date — electronic ROE (ROE Web) | Within **5 calendar days** after the end of the pay period in which the interruption occurred | Phase plan rule (N-09-T07 reminder); confirm with Service Canada ROE Web guide |
| Amended ROE | Corrects a submitted ROE; block 2 carries the serial number of the ROE amended or replaced | Appendix A |
| Records | The ROE data and its supporting payroll records are kept like other payroll records (6 years) | Confirm with Service Canada ROE Web guide |

## Blocks

`Source` is where Numo9 fills the block from: **org** (organisation settings), **worker** (worker
master, M-01), **payroll** (pay runs and lines, N-02/N-04), **user** (entered on the ROE form),
**ROE Web** (given by Service Canada).

| Block | Name | Holds | Source | Notes |
|---|---|---|---|---|
| 1 | Serial number | The ROE's number, assigned when it is issued in ROE Web | ROE Web → user | Numo9 stores it when the user records the submission (`ROE.serial_number`). Format of a ROE Web serial: `W` + 8 digits (confirm with Service Canada ROE Web guide) |
| 2 | Serial number of the ROE amended or replaced | 9 characters, `W` or `M` + 8 digits with leading zeros (e.g. `M00000099`) | user / the ROE amended | Optional; filled when an ROE amends another (`ROE.amends`) |
| 3 | Employer's payroll reference number | The employer's own reference for the worker or ROE | user / worker | Optional, free text (up to 15 characters — confirm with Service Canada ROE Web guide) |
| 4 | Employer's name and address | Legal name, address lines 1–3 | org | |
| 5 | CRA business number | The payroll program account: 9-digit BN + `RP` + 4 digits (e.g. `123456789RP0001`) | org | |
| 6 | Pay period type | `W` weekly, `B` bi-weekly, `S` semi-monthly, `E` semi-monthly non-standard, `M` monthly, `O` monthly non-standard, `H` 13 pay periods a year | payroll (pay schedule, N-02) | Table below |
| 7 | Employer's postal code | | org | |
| 8 | Social insurance number | 9 digits, valid check digit | worker | Masked in the UI; revealed with `payroll.sin.view` |
| 9 | Employee's name and address | First name, initial, last name, address, postal code | worker | |
| 10 | First day worked | First day worked since the last ROE (or since hire) | payroll / worker | |
| 11 | Last day for which paid | The last day the worker was paid insurable earnings for | payroll | |
| 12 | Final pay period ending date | End date of the pay period that includes block 11 | payroll | |
| 13 | Occupation | Job title | worker (position, M-02) | |
| 14 | Expected date of recall | `U` unknown (default), `N` not returning, `Y` recall expected on a date (date required) | user | `Y` is not allowed with reason codes E, G or M |
| 15A | Total insurable hours | Insurable hours of the last pay periods (count by pay-period type below) | payroll | |
| 15B | Total insurable earnings | Insurable earnings of the last pay periods (count below) | payroll | |
| 15C | Insurable earnings by pay period | Each pay period's insurable earnings, pay period 1 = the final pay period, going back | payroll | Count below; zero-earning periods are reported as 0.00 (confirm with Service Canada ROE Web guide) |
| 16 | Reason for issuing this ROE | Reason code (table below), contact person's name and telephone | user | |
| 17A | Vacation pay | Code, start and end dates (codes 3), amount | payroll (final pay, N-13) | Codes below |
| 17B | Statutory holiday pay | Holiday date and amount, for holidays after the last day for which paid | payroll (N-13) | Up to 10 holidays (confirm with Service Canada ROE Web guide) |
| 17C | Other monies | Code and amount (bonus, severance, pay in lieu of notice…) | payroll (N-03 item types) | Codes below |
| 18 | Comments | Free text for Service Canada | user | |
| 19 | Paid sick / maternity / parental / caregiver leave or wage-loss indemnity payments after the last day for which paid | Code, start date, amount, per day or per week | payroll / user | Codes below |
| 20 | Communication preferred in | `E` English or `F` French (default English) | worker (language) | |
| 21 | Telephone number | The issuer's telephone number | user | Paper form; confirm with Service Canada ROE Web guide |
| 22 | Issuer | Name of the person issuing the ROE, date of issue | user | Paper form; ROE Web records the signed-in issuer — confirm with Service Canada ROE Web guide |

## Pay-period types and the lookback

The number of **most recent consecutive pay periods** to report depends on the pay-period type
(block 6). Pay period 1 is the final pay period (block 12).

| Code | Pay-period type | 15A insurable hours | 15C earnings by pay period | 15B total insurable earnings |
|---|---|---|---|---|
| `W` | Weekly | 53 | 53 | 27 |
| `B` | Bi-weekly | 27 | 27 | 14 |
| `S` | Semi-monthly | 25 | 25 | 13 |
| `E` | Semi-monthly, non-standard | 25 | 25 | 13 |
| `M` | Monthly | 13 | 13 | 7 |
| `O` | Monthly, non-standard | 13 | 13 | 7 |
| `H` | 13 pay periods a year | 14 | 14 | 7 |

Source: ROE Web user requirements, Appendix A (the "53-week ROE" table); fewer periods when
employment was shorter. Numo9 stores these counts as data (`ROEPayPeriodRule`), so a change of
rules is a data change.

Notes for the auto-fill (N-09-T03), each to **confirm with Service Canada ROE Web guide**:

- The phase plan's card says "last 27 periods bi-weekly" for 15B/15C: 27 is the bi-weekly count for
  15A and 15C; 15B uses 14. The table above follows Appendix A.
- A worker paid on more than one pay schedule in the lookback (schedule changed): ROE Web expects
  one pay-period type per ROE; a change of payroll frequency is itself a reason to issue an ROE
  (code K12).
- Insurable earnings exclude non-insurable items (non-cash taxable benefits, N-03 flags) and stop at
  the EI maximum insurable earnings of the year (N-12 edition) only for the premium calculation —
  the ROE reports the insurable earnings paid.

## Reason codes (block 16)

| Code | Reason | Letter group |
|---|---|---|
| A00 | Shortage of work / end of contract or season | A — shortage of work |
| A01 | Employer bankruptcy or receivership | A |
| B00 | Strike or lockout | B — strike or lockout |
| D00 | Illness or injury | D — illness or injury |
| E00 | Quit | E — quit |
| E02 | Quit / follow spouse | E |
| E03 | Quit / return to school | E |
| E04 | Quit / health reasons | E |
| E05 | Quit / voluntary retirement | E |
| E06 | Quit / take another job | E |
| E09 | Quit / employer relocation | E |
| E10 | Quit / care for a dependant | E |
| E11 | Quit / to become self-employed | E |
| F00 | Maternity | F — maternity |
| G00 | Mandatory retirement | G — retirement |
| G07 | Retirement / approved workforce reduction | G |
| H00 | Work-Sharing | H — Work-Sharing |
| J00 | Apprentice training | J — apprentice training |
| K00 | Other | K — other |
| K12 | Other / change of payroll frequency | K |
| K13 | Other / change of ownership | K |
| K14 | Other / requested by Employment Insurance | K |
| K15 | Other / Canadian Forces — Queen's (King's) Regulations / Orders | K |
| K16 | Other / at the employee's request | K |
| K17 | Other / change of payroll service provider | K |
| M00 | Dismissal or suspension | M — dismissal |
| M08 | Dismissal / terminated within the probationary period | M |
| N00 | Leave of absence | N — leave of absence |
| P00 | Parental | P — parental |
| Z00 | Compassionate care / family caregiver | Z — caregiving |

There is no C, I, L, O, Q, R, S, T, U, V, W, X or Y reason. Source: ROE SAT user guide (G07 is
printed "G7" in one table there — the code is stored as `G07`; confirm with Service Canada ROE Web
guide). The earlier code C00 (return to school) is no longer in the list. Recall `Y` (block 14) is
refused with reasons E, G and M. The reason that needs an explanation in block 18 (K00 "Other") is
flagged in the data (`needs_comment`) for the validation step (N-09-T05) — confirm with Service
Canada ROE Web guide.

## Block 17A — vacation pay codes

| Code | Meaning |
|---|---|
| 1 | Included with each pay |
| 2 | Paid because no longer working |
| 3 | Paid for a vacation leave period (start and end dates) |
| 4 | Paid on the anniversary date |

## Block 17C — other monies codes

| Code | Meaning |
|---|---|
| B05–B11 | Bonus types (B05–B11 are distinct bonus codes in ROE Web: confirm each label with Service Canada ROE Web guide) |
| E00 | Severance pay |
| G00 | Gratuities |
| H00 | Honorariums |
| I00 | Sick leave credits |
| J00 | Retroactive pay adjustment |
| O00 | Other |
| Q00 | Profit sharing |
| R00 | Retiring allowance / retirement leave credits |
| S00 | Settlement pay |
| T00 | Payout of banked overtime |
| U12–U15 | Supplementary unemployment benefit (SUB) plan payments (types: confirm with Service Canada ROE Web guide) |
| Y00 | Pay in lieu of notice |

## Block 19 — special payments codes

| Code | Meaning |
|---|---|
| PSL01 | Paid sick leave |
| WLI01 | Wage-loss indemnity (not insurable for EI) |
| WLI02 | Wage-loss indemnity (insurable for EI) |
| MAT01 | Paid maternity, parental, compassionate care or family caregiver leave |

## Quebec

The ROE is federal (Employment Insurance): the same blocks for Quebec workers. Quebec Parental
Insurance Plan (QPIP) benefits are claimed from Quebec, but the ROE still records the interruption
(reasons F00 and P00 included) — confirm with Service Canada ROE Web guide.

## How Numo9 stores this (N-09-T02)

- `numo9.roe` (new app; no payroll/people migration): platform reference data seeded from
  `roe_reference.json` — `ROEReasonCode` (code, letter group, English name, French name,
  `recall_allowed`, `needs_comment`, `active`), `ROEPayPeriodRule` (pay-period type code, the three
  counts above), `ROEMoneyCode` (block 17A / 17C / 19 codes and names).
- `ROE` (organisation-owned, audited): the worker, the blocks above that are the ROE's own data
  (6, 10–14, 15A, 15B, 16, 18, 20–22, 2/serial), the status (draft → ready → submitted, amended by a
  new ROE linked to it), the due date; children `ROEPayPeriodEarning` (15C) and `ROEPayment`
  (17A / 17B / 17C / 19). Blocks 4, 5, 7, 8, 9 are read from the organisation and worker records at
  export time (not copied), so a corrected address is used on the next export.

## Auto-fill from payroll history (N-09-T03)

`numo9.roe.autofill` (a `prefill.PREFILL_PROVIDERS` provider) fills blocks 6, 11, 12, 15A, 15B and
15C of a new ROE from the worker's pay runs — posted or paid, or calculated / submitted / approved;
never drafts, voided runs, their reversal runs or runs ending before the first day worked (a
rehired worker's earlier employment stays out):

- **block 6** — the frequency of the pay schedule in force on the last day paid;
- **block 11** — the last day employed in the latest regular run with insurable earnings (the
  run's proration, never after the termination date); **block 12** — the end of the schedule's pay
  period containing it;
- **pay periods** — the schedule's periods from block 12 back (pay period 1 = the final pay period)
  to the one containing the first day worked, at most the larger of the type's counts above. A
  regular run's line belongs to the period containing its period end, an off-cycle run's (bonus,
  termination, correction) to the period containing its pay date — earnings are reported in the
  pay period they are paid in; a run paid after the final pay period counts in pay period 1
  (**confirm with Service Canada ROE Web guide**);
- **15C** — each period's EI-insurable earnings (`PayRunLine.bases["insurable"]`: non-cash
  benefits never count), every period of the 15C count, 0.00 for a period without earnings (a
  negative correction is reported as 0.00); **15B** — the sum of the first 15B-count periods;
- **15A** — insurable hours of the first 15A-count periods: the hours of the hourly items
  (regular, overtime, double time, hours worked on a holiday), else the line's hours, else for a
  salaried regular line its normal hours (hours per period of its pay, else 1,950 h a year ÷ the
  pay periods a year), prorated by the days paid;
- monies paid because of the separation are reported in block 17, not 15B / 15C
  (`autofill.SEPARATION_PROVIDERS`, next section);
- a worker paid on more than one schedule in the lookback: every run is placed in the periods of
  the schedule in force on the last day paid (one pay-period type per ROE; a change of payroll
  frequency is itself reason K12).

The form shows "prefilled from payroll" for these blocks; every value stays editable.

## Block 17 from the final pay (N-09-T04)

`numo9.roe.final_pay` (a `PREFILL_PROVIDERS` provider after the auto-fill, which gives block 11)
reads the **final pay**: the termination run (N-02 off-cycle), the regular run whose period ends on
or after the last day for which paid, and any other off-cycle run paid on or after it — posted or
calculated / submitted / approved, never drafts. Pay item codes map to ROE codes in the
`final_pay` section of `roe_reference.json` (data; each mapping to **confirm with Service Canada
ROE Web guide**):

| Block | From | ROE line |
|---|---|---|
| 17A | `vacation_pay` items — N-13 "Vacation pay on termination" or typed | one line, code 2 "Paid because no longer working", amounts summed |
| 17B | `stat_holiday_pay` items of an off-cycle run or typed by a person | dated with the province's statutory holidays observed after block 11 (within 60 days): the item's quantity takes that many holidays, the amount split evenly |
| 17C | items whose code maps: `severance` / `severance_pay` E00, `gratuities` G00, `honorarium` H00, `sick_leave_payout` I00, `retro_pay` J00, `profit_sharing` Q00, `retiring_allowance` R00, `settlement_pay` S00, `banked_overtime` T00, `pay_in_lieu` / `pay_in_lieu_of_notice` Y00 | one line per code, amounts summed |

Not in block 17: vacation pay generated each pay by a recurring pay item (included with each pay —
it stays in 15B / 15C), N-13's generated holiday pay of a regular run (it pays holidays before the
last day paid), and a holiday pay with no statutory holiday after block 11 (ordinary earnings).
The **insurable** part of every block 17 amount (its pay item's EI flag, N-03) is taken off its
pay period's 15C amount, so separation monies are never counted twice. A bonus is not mapped: it
is insurable earnings of the pay period it is paid in.

## Fixture terminations (N-09-T10)

`backend/tests/fixtures/compliance/payroll/roe_terminations.yaml` — five terminations whose ROE
blocks are worked by hand from the pay runs they describe and the rules above (the arithmetic is
written next to each), run by `tests/test_roe_fixtures.py` with real records (lifecycle, posted pay
runs and journals, termination run), the prefill, validation (no error), "ready" and the ROE Web
XML export:

| Termination | Block 6 | 10 → 11 / 12 | 15C periods | 15B | 15A | Block 17 |
|---|---|---|---|---|---|---|
| Laid off (A00), unpaid period, pay in lieu | B | 5 Jan → 13 / 21 Nov | 23 | 32,505.44 | 1,601.78 | 17A 2 1,046.15; 17C Y00 2,615.38 |
| Quit (E00), hourly, Labour Day week with overtime | W | 3 Aug → 30 / 31 Oct | 13 | 11,835.00 | 516.00 | 17A 2 473.40 |
| Dismissal (M00), bonus, non-insurable severance | S | 2 Mar → 22 / 30 Sep | 14 | 32,666.67 | 1,088.75 | 17A 2 1,234.00; 17C E00 5,000.00 |
| Québec, hourly, recall expected, French | B | 6 Apr → 14 / 15 Aug | 10 | 19,225.00 | 750.00 | 17A 2 769.00 |
| Rehire: first ROE submitted, second from the rehire | B | 4 May → 10 / 18 Jul | 6 | 12,703.28 | 364.28 | 17A 2 508.13 |

## Validation, export and workflow (N-09-T05 … T09)

- **Validation per block** (`numo9.roe.validation`): every problem is tied to its block with a
  `roe.v.…` code and is an error ("Fix before continuing") or a check ("Review"). The numbers come
  from the data above — the lookback counts per pay-period type (15C at most the 15C count, at
  least the pay periods since the first day worked; 15B = the sum of the first 15B-count
  periods), the reasons needing a comment or refusing a recall, the block 17 / 19 codes — and from
  the `validation` section of `roe_reference.json` (lines per block 17A 1 / 17B 10 / 17C 3 / 19 4,
  comment 160 characters, days per pay period, codes needing dates, telephone digits), each to
  **confirm with Service Canada ROE Web guide**.
- **Export** (`numo9.roe.export`): the ROE Web bulk XML is described as data in
  `backend/numo9/roe/data/roe_web_xml.json` (root `ROEHEADER`, one `ROE` per record, elements
  `B2` … `B20`, formats, lengths, optional / disabled elements — `B15B` is kept but disabled) —
  **confirm with Service Canada ROE Web guide** before production. Only a complete ROE is
  exported; the export is audited without block values. The printable summary
  (`numo9.roe.pdf`) masks the SIN.
- **Workflow** (`numo9.roe.workflow`): mark ready (complete only) ⇄ back to draft; record the
  submission with the ROE Web serial number (unique in the organisation); an amended ROE copies a
  submitted one into a draft with block 2, and moves the original to *amended* when submitted.
- **Reminders** (`numo9.roe.reminders`, job `numo9.roe.daily`): "due" from the day after the
  interruption and "overdue" the day after the due date, once each (`ROEReminder`).
- **API and screens**: `/api/v1/o/<org>/payroll/roe/` and `/o/<org>/payroll/roe` — see the user
  guide [Records of Employment (ROE)](../user-guide/roe.md).

