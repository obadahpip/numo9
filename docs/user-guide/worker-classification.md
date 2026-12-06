# Worker classification: employee or contractor

Before paying someone, decide whether they are an **employee** (source deductions and a T4) or a
**self-employed contractor** (no withholding, payments on a T4A). Numo9 helps you document that
decision with the CRA's factors, keeps the evidence and the reason, and applies the treatment from
the date you choose.

> **Not legal or tax advice.** Numo9 is software: it suggests, you decide, and you remain
> responsible for the determination and the source deductions that follow. When in doubt, ask the
> CRA for a CPP/EI ruling (form CPT1) or, in Québec, Revenu Québec.

## The questionnaire

Open a worker and choose **Classify** (or **Reassess**). The questionnaire uses the factor set in
force — version 1 is the CRA set:

| Factor | What it asks |
|---|---|
| Intention | What both parties meant to create, and whether they act that way |
| Control | Who decides how, when and where the work is done; helpers and subcontracting |
| Tools and equipment | Who supplies and pays for them; how big the investment is |
| Financial risk | Own expenses, possible losses, regular pay whatever the results |
| Opportunity for profit | Setting prices, other clients, earning more by managing the work |
| Integration | Whether the work is part of your business or of the worker's own business |

Each of the 19 questions is answered **Yes**, **No** or **Not sure**, with an optional note per
factor and **evidence** files (the agreement, invoices, a business registration — virus-scanned,
25 MB each). The rail shows how many questions of each factor are answered; the draft is saved and
can be resumed. For a Québec worker each factor shows the Civil Code note (contract of employment,
article 2085, or contract for services, article 2098); Revenu Québec decides for Québec.

## The suggestion

Each Yes / No answer points to employee, contractor or neither, with a weight. Numo9 adds the
points per side:

- **Contractor-leaning** when contractor answers carry at least 65 % of the points (the threshold
  is part of the factor set);
- **Employee-leaning** likewise for employee answers;
- **Inconclusive** otherwise, while a factor has no answer at all, or when every answer is
  "Not sure".

The **Why** list names every answer that counted, with its factor, and the questions answered
"Not sure". A suggestion is never a decision.

## The determination

You confirm the outcome yourself:

1. choose **Employee** or **Contractor** — you may choose against the suggestion (it is noted);
2. enter the **effective date** — not before the first day of employment, and after the latest
   determination (earlier determinations are never rewritten);
3. give the **reason** (required) — it is kept with the decision;
4. **Confirm determination**.

Every factor needs at least one answer first. Numo9 stores the outcome, the treatment, the date,
the reason, who confirmed and when, the suggestion at the time and the factor-set version, and
writes it to the audit log. The answers and evidence of a determined assessment can't change; to
change your mind, start a new assessment — it takes effect from its own date and appears in the
**history**.

## What changes

| From the effective date | Employee | Contractor |
|---|---|---|
| CPP or QPP, EI (QPIP in Québec), income tax | Withheld | Not withheld |
| Slip | T4 (and RL-1 in Québec) | T4A, box 048 (fees for services) |
| Regular pay runs | Yes | No — pay by bill or a contractor run |

Pay runs use the treatment in force on each **pay date**, so a mid-year change applies from the
first pay date on or after the effective date. Year-to-date earnings and deductions before that
date stay on the worker's record and slips. The worker's type on lists and the profile follows the
determination in force today; a determination dated in the future applies from its day.

### Paying a contractor

Contractors are paid through **accounts payable**, never through a pay run: a **contractor run**
creates one bill per contractor (to the worker's supplier contact, created on the first payment
with "issue T4A slips" ticked), approves it under the usual bill rules (routing, approval limits,
lock dates) and pays it in full from the bank account on the pay date. Nothing is withheld —
gross equals net — and GST/HST appears only when the contractor charges it. You can also enter a
contractor's invoice as an ordinary bill and pay it. Either way, the year-end T4A aggregator puts
the payments made while the worker is a contractor on the worker's **T4A, box 048** (or the box
mapped to the expense account), without GST/HST. A worker who is still an employee on the pay date
is refused: employees are paid through a pay run.

## For developers

- Models: `ClassificationFactorSet`, `Factor`, `FactorQuestion` (platform data, versioned; a
  published set is frozen), `ClassificationAssessment`, `FactorAnswer` — see the
  [data dictionary](../reference/data-dictionary.md#people-classification).
- Services: `numo9.people.classification` (`start_assessment`, `answer`, `attach_evidence`,
  `progress`, `determine`, `determinations`, `type_on`, `sync_worker_type`),
  `numo9.people.classification_engine` (`suggest`, `apply_suggestion`),
  `numo9.people.classification_copy` (disclaimer, guidance, localised questionnaire and "why"
  list in en-CA / fr-CA).
- **Payroll seam**: `payroll_treatment(worker, pay_date)` returns `withhold_cpp_qpp`,
  `withhold_ei`, `withhold_income_tax`, `slip` (`T4` / `T4A`), `t4a_box` (`048`) and
  `regular_run_allowed`. Pay runs (N-02), the statutory calculation (N-04) and slips (N-08) read it;
  never `Worker.type` directly.
- Audit: `people.classification.determined` on the worker (outcome, treatment, date, previous
  type, suggestion, whether the choice differs, factor-set version, reason).
- Contractor payments (N-11-T07): `numo9.people.contractor_payments` — `contractor_run(organisation,
  pay_date, [ContractorItem(...)], bank_account, user)` / `pay_contractor` (bill + bill payment,
  deductions 0.00), `supplier_contact(worker)`, `t4a_worksheet(worker, year)` (from
  `numo9.yearend.t4a.collect`); refusal codes `people.contractor_payment.*`.
- API (N-11-T08): `/api/v1/o/<org>/people/classifications` — list / start, `guidance`, `badges`,
  `history?worker=`, `<id>` (get / discard draft), `<id>/answers/<question>` (put / clear),
  `.../evidence`, `<id>/suggestion`, `<id>/determination`. Feature `payroll.classification.read` /
  `.write`; permissions `payroll.classification.view` / `.edit` / `.determine` (Payroll role,
  payroll specialist, owners and admins — not the HR role).
- Screens (N-11-T09 / T10): `/o/:org/people/employees/:id/classification` — questionnaire,
  determination card and history (`frontend/src/people/classification`); the badge column and
  Classification filter on the worker list and the badge with View determination (`Alt+C`) in the
  profile header.
- Still to come: treatment enforcement in runs and the T4A flag on the linked contact (N-11-T06).
