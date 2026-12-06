import { defineMessages } from "@/i18n";

/** "Tables in use" panel of payroll settings (N-12-T15). */
export const tm = defineMessages({
  title: {
    id: "payroll.editions.title",
    defaultMessage: "Tables in use",
    description: "Heading of the panel listing the CRA edition per jurisdiction",
  },
  intro: {
    id: "payroll.editions.intro",
    defaultMessage:
      "The CRA (and Revenu Québec) edition each jurisdiction's payroll uses on a date. A new edition applies to pay dates from its effective date; earlier pay dates keep the edition that was in force.",
    description: "Explanation under the panel heading",
  },
  date: {
    id: "payroll.editions.date",
    defaultMessage: "Pay date",
    description: "Label of the date field",
  },
  loading: {
    id: "payroll.editions.loading",
    defaultMessage: "Loading the tables in use…",
    description: "Loading",
  },
  unavailable: {
    id: "payroll.editions.unavailable",
    defaultMessage: "The tables in use can't be shown right now. Try again in a moment.",
    description: "Error",
  },
  none: {
    id: "payroll.editions.none",
    defaultMessage:
      "No CRA tables are in force on {date}. Payroll can't calculate pay dates before the Platform Owner activates an edition for them.",
    description: "No edition in force on the date",
  },
  colJurisdiction: {
    id: "payroll.editions.colJurisdiction",
    defaultMessage: "Jurisdiction",
    description: "Column",
  },
  colEdition: {
    id: "payroll.editions.colEdition",
    defaultMessage: "Edition",
    description: "Column",
  },
  colFrom: {
    id: "payroll.editions.colFrom",
    defaultMessage: "In force from",
    description: "Column",
  },
  colUntil: { id: "payroll.editions.colUntil", defaultMessage: "Until", description: "Column" },
  ongoing: {
    id: "payroll.editions.ongoing",
    defaultMessage: "Until a new edition",
    description: "Open-ended edition",
  },
  historyTitle: {
    id: "payroll.editions.historyTitle",
    defaultMessage: "Editions over time",
    description: "Sub-heading",
  },
  inUse: {
    id: "payroll.editions.inUse",
    defaultMessage: "In use on {date}",
    description: "Badge on the edition in use",
  },
  upcoming: {
    id: "payroll.editions.upcoming",
    defaultMessage: "Applies from {date}",
    description: "Badge on a later edition",
  },
  period: {
    id: "payroll.editions.period",
    defaultMessage: "{from} to {until}",
    description: "Period of an edition (until is its last day)",
  },
  from: {
    id: "payroll.editions.from",
    defaultMessage: "From {from}",
    description: "Open-ended period",
  },
});
