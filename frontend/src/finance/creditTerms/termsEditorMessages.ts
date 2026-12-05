import { defineMessages } from "@/i18n";

/** The payment terms master and its editor (FN-04-T13, wireframe FN-04.1). */
export const tm = defineMessages({
  title: {
    id: "finance.creditTerms.editor.title",
    defaultMessage: "Payment terms",
    description: "Heading of Settings › Payment terms",
  },
  intro: {
    id: "finance.creditTerms.editor.intro",
    defaultMessage:
      "The terms picked on contacts, invoices and bills: when payment is due, the early-payment discount and late interest.",
    description: "Explanation under the Payment terms heading",
  },
  add: {
    id: "finance.creditTerms.editor.add",
    defaultMessage: "Add payment term",
    description: "Button: start a new payment term",
  },
  colName: {
    id: "finance.creditTerms.editor.colName",
    defaultMessage: "Term",
    description: "Column heading: the payment term's name",
  },
  colSummary: {
    id: "finance.creditTerms.editor.colSummary",
    defaultMessage: "Summary",
    description: "Column heading: the term's summary sentence",
  },
  colStatus: {
    id: "finance.creditTerms.editor.colStatus",
    defaultMessage: "Status",
    description: "Column heading: active or archived",
  },
  active: {
    id: "finance.creditTerms.editor.active",
    defaultMessage: "Active",
    description: "Term status: active",
  },
  archived: {
    id: "finance.creditTerms.editor.archived",
    defaultMessage: "Archived",
    description: "Term status: archived",
  },
  edit: {
    id: "finance.creditTerms.editor.edit",
    defaultMessage: "Edit {name}",
    description: "Button: edit a payment term (name of the term)",
  },
  editButton: {
    id: "finance.creditTerms.editor.editButton",
    defaultMessage: "Edit",
    description: "Visible text of the button editing a term (its accessible name adds the term)",
  },
  editTitle: {
    id: "finance.creditTerms.editor.editTitle",
    defaultMessage: "Edit payment term — {name}",
    description: "Heading of the term editor for an existing term",
  },
  newTitle: {
    id: "finance.creditTerms.editor.newTitle",
    defaultMessage: "New payment term",
    description: "Heading of the term editor for a new term",
  },
  nameEn: {
    id: "finance.creditTerms.editor.nameEn",
    defaultMessage: "Name (English)",
    description: "Field label: the term's English name",
  },
  nameFr: {
    id: "finance.creditTerms.editor.nameFr",
    defaultMessage: "Name (French)",
    description: "Field label: the term's French name",
  },
  dueSection: {
    id: "finance.creditTerms.editor.dueSection",
    defaultMessage: "Due date",
    description: "Section heading: how the due date is worked out",
  },
  termsType: {
    id: "finance.creditTerms.editor.termsType",
    defaultMessage: "Due date is",
    description: "Field label: the due-date type",
  },
  days_after_document: {
    id: "finance.creditTerms.editor.daysAfterDocument",
    defaultMessage: "Days after the document date",
    description: "Due-date type option",
  },
  days_after_month_end: {
    id: "finance.creditTerms.editor.daysAfterMonthEnd",
    defaultMessage: "Days after the end of the month",
    description: "Due-date type option",
  },
  day_of_following_month: {
    id: "finance.creditTerms.editor.dayOfFollowingMonth",
    defaultMessage: "Day of the following month",
    description: "Due-date type option",
  },
  day_of_current_month: {
    id: "finance.creditTerms.editor.dayOfCurrentMonth",
    defaultMessage: "Day of the current month",
    description: "Due-date type option",
  },
  days: {
    id: "finance.creditTerms.editor.days",
    defaultMessage: "Days or day of the month",
    description: "Field label: number of days, or the day of the month for day-of-month types",
  },
  discountSection: {
    id: "finance.creditTerms.editor.discountSection",
    defaultMessage: "Early-payment discount",
    description: "Section heading: the early-payment discount (E-07)",
  },
  discountPct: {
    id: "finance.creditTerms.editor.discountPct",
    defaultMessage: "Discount (%)",
    description: "Field label: early-payment discount percent",
  },
  discountDays: {
    id: "finance.creditTerms.editor.discountDays",
    defaultMessage: "If paid within (days)",
    description: "Field label: the discount window in days",
  },
  discountBase: {
    id: "finance.creditTerms.editor.discountBase",
    defaultMessage: "Discount is a percent of",
    description: "Field label: what the discount percent applies to",
  },
  baseTotal: {
    id: "finance.creditTerms.editor.baseTotal",
    defaultMessage: "The total with tax",
    description: "Discount base option",
  },
  basePreTax: {
    id: "finance.creditTerms.editor.basePreTax",
    defaultMessage: "The amount before tax",
    description: "Discount base option",
  },
  taxAdjust: {
    id: "finance.creditTerms.editor.taxAdjust",
    defaultMessage: "The discount also reduces the sales tax",
    description: "Checkbox: the discount's GST/HST and QST share posts to the tax accounts",
  },
  interestSection: {
    id: "finance.creditTerms.editor.interestSection",
    defaultMessage: "Late interest",
    description: "Section heading: late-payment interest (FN-04)",
  },
  rate: {
    id: "finance.creditTerms.editor.rate",
    defaultMessage: "Rate (%)",
    description: "Field label: the late-interest rate",
  },
  period: {
    id: "finance.creditTerms.editor.period",
    defaultMessage: "Per",
    description: "Field label: the rate is per month or per year",
  },
  month: {
    id: "finance.creditTerms.editor.month",
    defaultMessage: "Month",
    description: "Late-interest period option",
  },
  year: {
    id: "finance.creditTerms.editor.year",
    defaultMessage: "Year",
    description: "Late-interest period option",
  },
  method: {
    id: "finance.creditTerms.editor.method",
    defaultMessage: "Interest",
    description: "Group label: simple or compound interest",
  },
  simple: {
    id: "finance.creditTerms.editor.simple",
    defaultMessage: "Simple",
    description: "Interest method option",
  },
  compound: {
    id: "finance.creditTerms.editor.compound",
    defaultMessage: "Compound",
    description: "Interest method option",
  },
  grace: {
    id: "finance.creditTerms.editor.grace",
    defaultMessage: "Grace period (days after the due date)",
    description: "Field label: grace days",
  },
  minimum: {
    id: "finance.creditTerms.editor.minimum",
    defaultMessage: "Minimum charge (invoice currency)",
    description: "Field label: minimum interest charge",
  },
  basis: {
    id: "finance.creditTerms.editor.basis",
    defaultMessage:
      "Basis: the overdue balance, day by day (partial payments lower it from their date). Day count actual/365. Once the grace period has passed, interest runs from the due date. Never charged on disputed invoices or for customers who opted out of reminders.",
    description: "How late interest is calculated",
  },
  rateRange: {
    id: "finance.creditTerms.editor.rateRange",
    defaultMessage:
      "Late interest is from 0 to 100 % a year (a monthly rate is checked × 12: {annual} % a year).",
    description: "Error: the late-interest rate is out of range (annual equivalent)",
  },
  summaryTitle: {
    id: "finance.creditTerms.editor.summaryTitle",
    defaultMessage: "Summary (what customers and suppliers read)",
    description: "Heading of the live summary sentence panel",
  },
  english: {
    id: "finance.creditTerms.editor.english",
    defaultMessage: "English",
    description: "Label of the English summary sentence",
  },
  french: {
    id: "finance.creditTerms.editor.french",
    defaultMessage: "Français",
    description: "Label of the French summary sentence (always written in French)",
  },
  summaryHint: {
    id: "finance.creditTerms.editor.summaryHint",
    defaultMessage: "Updates as you type; shown on invoices, bills and the terms picker.",
    description: "Hint under the summary sentences",
  },
  save: {
    id: "finance.creditTerms.editor.save",
    defaultMessage: "Save term",
    description: "Button: save the payment term",
  },
  cancel: {
    id: "finance.creditTerms.editor.cancel",
    defaultMessage: "Cancel",
    description: "Button: close the editor without saving",
  },
  archive: {
    id: "finance.creditTerms.editor.archive",
    defaultMessage: "Archive",
    description: "Button: archive the payment term",
  },
  restore: {
    id: "finance.creditTerms.editor.restore",
    defaultMessage: "Restore",
    description: "Button: restore an archived payment term",
  },
  saved: {
    id: "finance.creditTerms.editor.saved",
    defaultMessage: "Payment term {name} saved.",
    description: "Status after saving a term",
  },
  failed: {
    id: "finance.creditTerms.editor.failed",
    defaultMessage: "The payment term couldn't be saved. Review the fields marked.",
    description: "Alert when the server refuses the term",
  },
  unavailable: {
    id: "finance.creditTerms.editor.unavailable",
    defaultMessage: "The payment terms couldn't be loaded.",
    description: "Alert when the list fails to load",
  },
});
