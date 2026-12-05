import { defineMessages } from "@/i18n";

/** Finance reports (FN-05-T12, wireframes FN-05.1 and FN-05.3). */
export const fim = defineMessages({
  scheduleHeading: {
    id: "reports.finance.scheduleHeading",
    defaultMessage: "Schedule lines",
    description: "Loan drill drawer: heading of the loan's schedule lines in the figure's period",
  },
  scheduleEmpty: {
    id: "reports.finance.scheduleEmpty",
    defaultMessage: "No schedule line in this period.",
    description: "Loan drill drawer: the loan has no schedule line in the period",
  },
  scheduleLine: {
    id: "reports.finance.scheduleLine",
    defaultMessage: "No. {n} · {date}",
    description: "Loan drill drawer: a schedule line — payment number and payment date",
  },
  principal: {
    id: "reports.finance.principal",
    defaultMessage: "Principal {amount}",
    description: "Loan drill drawer: principal of a schedule line",
  },
  interest: {
    id: "reports.finance.interest",
    defaultMessage: "Interest {amount}",
    description: "Loan drill drawer: interest of a schedule line",
  },
  status: {
    id: "reports.finance.status",
    defaultMessage: "{status, select, posted {Posted} skipped {Skipped} other {Scheduled}}",
    description: "Loan drill drawer: status of a schedule line",
  },
  journal: {
    id: "reports.finance.journal",
    defaultMessage: "Journal {number}",
    description: "Loan drill drawer: link to the journal that posted a schedule line",
  },
  openLoan: {
    id: "reports.finance.openLoan",
    defaultMessage: "Open the loan",
    description: "Loan drill drawer: link to the loan's page (schedule tab)",
  },
  scheduleFailed: {
    id: "reports.finance.scheduleFailed",
    defaultMessage: "The schedule couldn't be loaded.",
    description: "Loan drill drawer: the schedule request failed",
  },
  suggestionHeading: {
    id: "reports.finance.suggestionHeading",
    defaultMessage: "Tax adjustment suggestions",
    description: "Interest report (tax / side by side): heading of the suggestion card",
  },
  suggestionNone: {
    id: "reports.finance.suggestionNone",
    defaultMessage: "No not-deductible penalty interest in this period: nothing to adjust.",
    description: "Suggestion card: nothing to suggest",
  },
  suggestionPenalty: {
    id: "reports.finance.suggestionPenalty",
    defaultMessage: "Not-deductible penalty interest — {amount}",
    description: "Suggestion card: the not-deductible penalty interest of the period",
  },
  suggestionWhat: {
    id: "reports.finance.suggestionWhat",
    defaultMessage:
      "Draft tax-adjustment journal dated {date}, tax book only: Fines and penalties (Schedule 1 line {line}).",
    description: "Suggestion card: what the draft journal will be",
  },
  suggestionLine: {
    id: "reports.finance.suggestionLine",
    defaultMessage: "{side, select, debit {Dr} other {Cr}} {account} · {amount}",
    description: "Suggestion card: one proposed journal line (debit or credit, account, amount)",
  },
  existing: {
    id: "reports.finance.existing",
    defaultMessage:
      "Already drafted for this period: {status, select, posted {posted journal} other {draft journal}} — open it",
    description: "Suggestion card: link to the journal already made for the period",
  },
  createDraft: {
    id: "reports.finance.createDraft",
    defaultMessage: "Create draft",
    description: "Suggestion card: button creating the draft tax-adjustment journal",
  },
  created: {
    id: "reports.finance.created",
    defaultMessage: "Draft journal created. A person reviews and posts it.",
    description: "Suggestion card: the draft was created",
  },
  failed: {
    id: "reports.finance.failed",
    defaultMessage: "The suggestion couldn't be loaded.",
    description: "Suggestion card: the request failed",
  },
});
