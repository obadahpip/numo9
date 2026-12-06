import { defineMessages } from "@/i18n";

/** "Explain this deduction" drawer (N-04-T25): chrome, step names, amounts, notes, warnings. */
export const xm = defineMessages({
  title: {
    id: "payroll.explain.title",
    defaultMessage: "Explain this deduction — {worker} · {subject}",
    description: "Drawer title: the employee and what is explained",
  },
  subjectPension: {
    id: "payroll.explain.subjectPension",
    defaultMessage: "CPP / QPP",
    description: "Drawer subject: pension contributions",
  },
  subjectPremiums: {
    id: "payroll.explain.subjectPremiums",
    defaultMessage: "EI / QPIP",
    description: "Drawer subject: EI and QPIP premiums",
  },
  subjectTax: {
    id: "payroll.explain.subjectTax",
    defaultMessage: "Income tax",
    description: "Drawer subject: federal and provincial income tax",
  },
  subjectAll: {
    id: "payroll.explain.subjectAll",
    defaultMessage: "All source deductions",
    description: "Drawer subject: every statutory amount of the line",
  },
  intro: {
    id: "payroll.explain.intro",
    defaultMessage:
      "Each amount worked out step by step with the payroll tables in force on the pay date. Nothing is recalculated: this is what the run stored.",
    description: "Drawer description",
  },
  close: { id: "payroll.explain.close", defaultMessage: "Close", description: "Close the drawer" },
  loading: {
    id: "payroll.explain.loading",
    defaultMessage: "Loading the calculation…",
    description: "While the explanation loads",
  },
  unavailable: {
    id: "payroll.explain.unavailable",
    defaultMessage: "The calculation can't be shown right now. Try again in a moment.",
    description: "Error loading the explanation",
  },
  neverCalculated: {
    id: "payroll.explain.neverCalculated",
    defaultMessage:
      "This run hasn't been calculated yet. Calculate it on the Hours & earnings step, then explain its amounts.",
    description: "The run was never calculated",
  },
  notCalculated: {
    id: "payroll.explain.notCalculated",
    defaultMessage:
      "No payroll tables were in force for this pay date, so no source deductions were calculated.",
    description: "Fallback when the line couldn't be calculated",
  },
  stale: {
    id: "payroll.explain.stale",
    defaultMessage:
      "This run changed after it was calculated. Recalculate to refresh this explanation.",
    description: "The run is stale",
  },
  details: {
    id: "payroll.explain.details",
    defaultMessage: "Calculation details",
    description: "Accessible name of the details list",
  },
  edition: {
    id: "payroll.explain.edition",
    defaultMessage: "Payroll tables",
    description: "Label: the edition used",
  },
  payDate: { id: "payroll.explain.payDate", defaultMessage: "Pay date", description: "Label" },
  province: {
    id: "payroll.explain.province",
    defaultMessage: "Province of employment",
    description: "Label",
  },
  periods: {
    id: "payroll.explain.periods",
    defaultMessage: "Pay periods a year (P)",
    description: "Label: T4127 P",
  },
  amountsTitle: {
    id: "payroll.explain.amountsTitle",
    defaultMessage: "Amounts on this pay",
    description: "Heading of the amounts list",
  },
  deducted: {
    id: "payroll.explain.deducted",
    defaultMessage: "Deducted from the employee",
    description: "Group of amounts",
  },
  employerPaid: {
    id: "payroll.explain.employerPaid",
    defaultMessage: "Paid by the employer",
    description: "Group of amounts",
  },
  employerOf: {
    id: "payroll.explain.employerOf",
    defaultMessage: "Employer {name}",
    description: "An employer amount: 'Employer CPP'",
  },
  maximaTitle: {
    id: "payroll.explain.maximaTitle",
    defaultMessage: "Maximums",
    description: "Heading of the maxima reached",
  },
  maximumReached: {
    id: "payroll.explain.maximumReached",
    defaultMessage:
      "{worker} reached the {year} {plan} maximum ({maximum}) on this run. No {plan} is deducted for the rest of {year}.",
    description: "A year-to-date maximum reached on this run",
  },
  maximumBadge: {
    id: "payroll.explain.maximumBadge",
    defaultMessage: "{plan} max reached",
    description: "Short badge: a maximum reached on this run",
  },
  warningsTitle: {
    id: "payroll.explain.warningsTitle",
    defaultMessage: "To review",
    description: "Heading of the calculation warnings",
  },
  stepsTitle: {
    id: "payroll.explain.stepsTitle",
    defaultMessage: "Step by step",
    description: "Heading of the trace",
  },
  showAll: {
    id: "payroll.explain.showAll",
    defaultMessage: "Open all steps",
    description: "Button: expand every step",
  },
  stepWithAmount: {
    id: "payroll.explain.stepWithAmount",
    defaultMessage: "{name} — {amount}",
    description: "A step's name with the amount it produced",
  },
  stepCaption: {
    id: "payroll.explain.stepCaption",
    defaultMessage: "{name}: variables, values and formulas",
    description: "Caption of a step's table (screen readers)",
  },
  colVariable: {
    id: "payroll.explain.colVariable",
    defaultMessage: "Variable",
    description: "Column",
  },
  colValue: { id: "payroll.explain.colValue", defaultMessage: "Value", description: "Column" },
  colFormula: {
    id: "payroll.explain.colFormula",
    defaultMessage: "How it's worked out",
    description: "Column: formula and arithmetic",
  },
  editionOf: {
    id: "payroll.explain.editionOf",
    defaultMessage: "Tables: {edition}",
    description: "An entry from another edition than the line's",
  },
  yes: { id: "payroll.explain.yes", defaultMessage: "Yes", description: "Boolean value" },
  no: { id: "payroll.explain.no", defaultMessage: "No", description: "Boolean value" },
  none: { id: "payroll.explain.none", defaultMessage: "—", description: "Empty value" },
  shortcutHint: {
    id: "payroll.explain.shortcutHint",
    defaultMessage: "Press E to explain the selected employee's deductions.",
    description: "Keyboard hint near the breakdown",
  },
  explainCell: {
    id: "payroll.explain.explainCell",
    defaultMessage: "Explain {subject} for {worker}",
    description: "Accessible name of an ⓘ button",
  },
  // Steps
  stepInputs: {
    id: "payroll.explain.stepInputs",
    defaultMessage: "Rounding to the cent",
    description: "Trace step: per-pay amounts rounded (ADR-0016)",
  },
  stepCpp: {
    id: "payroll.explain.stepCpp",
    defaultMessage: "CPP contribution",
    description: "Step",
  },
  stepCpp2: {
    id: "payroll.explain.stepCpp2",
    defaultMessage: "CPP2 — second additional contribution",
    description: "Step",
  },
  stepQpp: {
    id: "payroll.explain.stepQpp",
    defaultMessage: "QPP contribution",
    description: "Step",
  },
  stepQpp2: {
    id: "payroll.explain.stepQpp2",
    defaultMessage: "QPP2 — second additional contribution",
    description: "Step",
  },
  stepEi: { id: "payroll.explain.stepEi", defaultMessage: "EI premium", description: "Step" },
  stepQpip: { id: "payroll.explain.stepQpip", defaultMessage: "QPIP premium", description: "Step" },
  stepFederal: {
    id: "payroll.explain.stepFederal",
    defaultMessage: "Federal income tax",
    description: "Step",
  },
  stepProvincial: {
    id: "payroll.explain.stepProvincial",
    defaultMessage: "Provincial income tax ({province})",
    description: "Step: the province's code",
  },
  stepQuebec: {
    id: "payroll.explain.stepQuebec",
    defaultMessage: "Quebec income tax (Revenu Québec)",
    description: "Step: provincial tax for Quebec employment",
  },
  stepBonus: {
    id: "payroll.explain.stepBonus",
    defaultMessage: "Bonus method — tax on the non-periodic payment",
    description: "Step",
  },
  // Item codes
  codeCpp: { id: "payroll.explain.codeCpp", defaultMessage: "CPP", description: "Item" },
  codeCpp2: { id: "payroll.explain.codeCpp2", defaultMessage: "CPP2", description: "Item" },
  codeQpp: { id: "payroll.explain.codeQpp", defaultMessage: "QPP", description: "Item" },
  codeQpp2: { id: "payroll.explain.codeQpp2", defaultMessage: "QPP2", description: "Item" },
  codeEi: { id: "payroll.explain.codeEi", defaultMessage: "EI", description: "Item" },
  codeQpip: { id: "payroll.explain.codeQpip", defaultMessage: "QPIP", description: "Item" },
  codeFederalTax: {
    id: "payroll.explain.codeFederalTax",
    defaultMessage: "Federal income tax",
    description: "Item",
  },
  codeProvincialTax: {
    id: "payroll.explain.codeProvincialTax",
    defaultMessage: "Provincial income tax",
    description: "Item",
  },
  codeQuebecTax: {
    id: "payroll.explain.codeQuebecTax",
    defaultMessage: "Quebec income tax",
    description: "Item",
  },
  // Notes left by a step (message codes)
  noteMaxReached: {
    id: "payroll.explain.noteMaxReached",
    defaultMessage:
      "Maximum reached on this pay: only the room left under the year's maximum was deducted.",
    description: "Trace note payroll.calc.*_max_reached",
  },
  noteUnderAge: {
    id: "payroll.explain.noteUnderAge",
    defaultMessage: "No contribution: the employee is under 18 on the pay date.",
    description: "Trace note",
  },
  noteOverAge: {
    id: "payroll.explain.noteOverAge",
    defaultMessage: "No contribution: the employee is past the plan's age limit on the pay date.",
    description: "Trace note",
  },
  noteElection: {
    id: "payroll.explain.noteElection",
    defaultMessage: "No contribution: the employee elected to stop contributing (CPT30).",
    description: "Trace note",
  },
  noteDisability: {
    id: "payroll.explain.noteDisability",
    defaultMessage: "No contribution: the employee receives a CPP or QPP disability pension.",
    description: "Trace note",
  },
  noteNotWithheld: {
    id: "payroll.explain.noteNotWithheld",
    defaultMessage: "Not withheld: the worker's classification has no source deductions.",
    description: "Trace note",
  },
  noteEiExempt: {
    id: "payroll.explain.noteEiExempt",
    defaultMessage: "EI-exempt: the employee controls more than 40 % of the voting shares.",
    description: "Trace note",
  },
  noteEiReducedRate: {
    id: "payroll.explain.noteEiReducedRate",
    defaultMessage: "The organisation's reduced EI rate was used for the employer premium.",
    description: "Trace note",
  },
  noteTd1Exempt: {
    id: "payroll.explain.noteTd1Exempt",
    defaultMessage: "The TD1 says no tax is to be withheld.",
    description: "Trace note",
  },
  notePlanChange: {
    id: "payroll.explain.notePlanChange",
    defaultMessage:
      "Contributions to the other plan earlier this year (province change) count toward this maximum.",
    description: "Trace note",
  },
  noteBonusNoExemption: {
    id: "payroll.explain.noteBonusNoExemption",
    defaultMessage: "No basic exemption on a non-periodic payment paid on its own.",
    description: "Trace note",
  },
  noteRounded: {
    id: "payroll.explain.noteRounded",
    defaultMessage: "Rounded to the cent, half up (the figure before rounding is shown).",
    description: "Trace note",
  },
  noteFloored: {
    id: "payroll.explain.noteFloored",
    defaultMessage: "The result was negative, so nothing is deducted.",
    description: "Trace note",
  },
  noteTd1Missing: {
    id: "payroll.explain.noteTd1Missing",
    defaultMessage: "No TD1 on file: the basic personal amount was used (claim code 1).",
    description: "Trace note and warning people.td1.missing",
  },
  notePrescribedZone: {
    id: "payroll.explain.notePrescribedZone",
    defaultMessage:
      "The TD1 claims the northern residents deduction, but no annual amount is recorded for the employee.",
    description: "Warning payroll.calc.prescribed_zone_amount",
  },
  noteBonusNoRegular: {
    id: "payroll.explain.noteBonusNoRegular",
    defaultMessage:
      "No regular pay was found, so the payment was taxed as if it were the year's only income.",
    description: "Warning payroll.calc.bonus_no_regular_pay",
  },
  noteBonusEstimate: {
    id: "payroll.explain.noteBonusEstimate",
    defaultMessage:
      "Regular pay per period was estimated from the employee's pay record (salary or hourly rate).",
    description: "Warning payroll.calc.bonus_regular_estimate",
  },
  noteOther: {
    id: "payroll.explain.noteOther",
    defaultMessage: "Note: {code}",
    description: "A note code without a message yet",
  },
});
