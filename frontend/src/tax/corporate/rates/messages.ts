/** Messages of the corporate tax rates screens (G-08-T17; French in G-08-T21). */
import { defineMessages } from "@/i18n";

export const ratesMessages = defineMessages({
  platformTitle: {
    id: "corporateTax.rates.platformTitle",
    defaultMessage: "Corporate tax rates",
    description: "Heading of the console rates screen",
  },
  orgTitle: {
    id: "corporateTax.rates.orgTitle",
    defaultMessage: "Corporate tax rates",
    description: "Heading of an organisation's rates screen",
  },
  intro: {
    id: "corporateTax.rates.intro",
    defaultMessage:
      "Federal and provincial rates and business limits are data with effective dates. A change is a new row: the open row ends the day before. A rate effective next year never changes this year's computation.",
    description: "Intro of the rates screen",
  },
  clientToConfirm: {
    id: "corporateTax.rates.clientToConfirm",
    defaultMessage: "Seeded from the published 2026 tables — client to confirm.",
    description: "Note about the seeded values",
  },
  filter: {
    id: "corporateTax.rates.filter",
    defaultMessage: "Jurisdiction",
    description: "Filter of the rates table",
  },
  all: {
    id: "corporateTax.rates.all",
    defaultMessage: "All",
    description: "Filter option: every jurisdiction",
  },
  colJurisdiction: {
    id: "corporateTax.rates.colJurisdiction",
    defaultMessage: "Jurisdiction",
    description: "Rates column",
  },
  colType: {
    id: "corporateTax.rates.colType",
    defaultMessage: "Type",
    description: "Rates column",
  },
  colRate: {
    id: "corporateTax.rates.colRate",
    defaultMessage: "Rate",
    description: "Rates column",
  },
  colLimit: {
    id: "corporateTax.rates.colLimit",
    defaultMessage: "Business limit",
    description: "Rates column",
  },
  colFrom: {
    id: "corporateTax.rates.colFrom",
    defaultMessage: "Effective from",
    description: "Rates column",
  },
  colTo: {
    id: "corporateTax.rates.colTo",
    defaultMessage: "Effective to",
    description: "Rates column",
  },
  colSource: {
    id: "corporateTax.rates.colSource",
    defaultMessage: "Source and note",
    description: "Rates column",
  },
  colConfirmed: {
    id: "corporateTax.rates.colConfirmed",
    defaultMessage: "Client confirmed",
    description: "Rates column",
  },
  open: {
    id: "corporateTax.rates.open",
    defaultMessage: "Open",
    description: "Effective-to cell of an open-ended row",
  },
  ratePercent: {
    id: "corporateTax.rates.ratePercent",
    defaultMessage: "{rate} %",
    description: "A rate in the table",
  },
  yes: {
    id: "corporateTax.rates.yes",
    defaultMessage: "Yes",
    description: "Confirmed",
  },
  no: {
    id: "corporateTax.rates.no",
    defaultMessage: "No",
    description: "Not confirmed",
  },
  confirmRate: {
    id: "corporateTax.rates.confirmRate",
    defaultMessage: "Mark confirmed",
    description: "Button: the client confirmed the rate",
  },
  confirmRateLabel: {
    id: "corporateTax.rates.confirmRateLabel",
    defaultMessage: "Mark the {jurisdiction} {type} rate from {date} confirmed",
    description: "Accessible label of Mark confirmed",
  },
  addTitle: {
    id: "corporateTax.rates.addTitle",
    defaultMessage: "Add a rate",
    description: "Heading of the add form (console)",
  },
  proposeTitle: {
    id: "corporateTax.rates.proposeTitle",
    defaultMessage: "Propose an override",
    description: "Heading of the proposal form (organisation)",
  },
  proposeIntro: {
    id: "corporateTax.rates.proposeIntro",
    defaultMessage:
      "Rates are the same for every organisation: the platform owner reviews your proposal before it applies.",
    description: "Intro of the proposal form",
  },
  fieldJurisdiction: {
    id: "corporateTax.rates.fieldJurisdiction",
    defaultMessage: "Jurisdiction",
    description: "Form field",
  },
  fieldType: {
    id: "corporateTax.rates.fieldType",
    defaultMessage: "Rate type",
    description: "Form field",
  },
  fieldRate: {
    id: "corporateTax.rates.fieldRate",
    defaultMessage: "Rate (%)",
    description: "Form field",
  },
  fieldLimit: {
    id: "corporateTax.rates.fieldLimit",
    defaultMessage: "Business limit (small business only)",
    description: "Form field",
  },
  fieldFrom: {
    id: "corporateTax.rates.fieldFrom",
    defaultMessage: "Effective from",
    description: "Form field",
  },
  fieldTo: {
    id: "corporateTax.rates.fieldTo",
    defaultMessage: "Effective to (optional)",
    description: "Form field",
  },
  fieldSource: {
    id: "corporateTax.rates.fieldSource",
    defaultMessage: "Source",
    description: "Form field",
  },
  fieldNote: {
    id: "corporateTax.rates.fieldNote",
    defaultMessage: "Note",
    description: "Form field",
  },
  fieldWhy: {
    id: "corporateTax.rates.fieldWhy",
    defaultMessage: "Why (the source of the rate)",
    description: "Form field of a proposal",
  },
  endPrevious: {
    id: "corporateTax.rates.endPrevious",
    defaultMessage: "End the open rate the day before",
    description: "Checkbox of the add form",
  },
  typeSmall: {
    id: "corporateTax.rates.typeSmall",
    defaultMessage: "Small business rate",
    description: "Rate type option",
  },
  typeGeneral: {
    id: "corporateTax.rates.typeGeneral",
    defaultMessage: "General rate",
    description: "Rate type option",
  },
  typeAbatement: {
    id: "corporateTax.rates.typeAbatement",
    defaultMessage: "Federal abatement",
    description: "Rate type option",
  },
  add: {
    id: "corporateTax.rates.add",
    defaultMessage: "Add rate",
    description: "Submit of the add form",
  },
  propose: {
    id: "corporateTax.rates.propose",
    defaultMessage: "Send proposal",
    description: "Submit of the proposal form",
  },
  added: {
    id: "corporateTax.rates.added",
    defaultMessage: "Rate added: {jurisdiction} {rate} % from {date}.",
    description: "Status after adding",
  },
  proposed: {
    id: "corporateTax.rates.proposed",
    defaultMessage: "Proposal sent to the platform owner.",
    description: "Status after proposing",
  },
  proposalsTitle: {
    id: "corporateTax.rates.proposalsTitle",
    defaultMessage: "Proposals",
    description: "Heading of the proposals list",
  },
  noProposals: {
    id: "corporateTax.rates.noProposals",
    defaultMessage: "No proposals.",
    description: "Empty proposals list",
  },
  proposalLine: {
    id: "corporateTax.rates.proposalLine",
    defaultMessage: "{jurisdiction} {type} {rate} % from {date} — {organisation}",
    description: "One proposal",
  },
  proposalBy: {
    id: "corporateTax.rates.proposalBy",
    defaultMessage: "Proposed by {name}: {note}",
    description: "Who proposed and why",
  },
  accept: {
    id: "corporateTax.rates.accept",
    defaultMessage: "Accept",
    description: "Button: accept a proposal (adds the rate)",
  },
  reject: {
    id: "corporateTax.rates.reject",
    defaultMessage: "Reject",
    description: "Button: reject a proposal",
  },
  rejectNote: {
    id: "corporateTax.rates.rejectNote",
    defaultMessage: "Reason for rejecting",
    description: "Field: why the proposal is rejected",
  },
  decisionNote: {
    id: "corporateTax.rates.decisionNote",
    defaultMessage: "Decision: {note}",
    description: "Decision note of a decided proposal",
  },
  failed: {
    id: "corporateTax.rates.failed",
    defaultMessage: "The rates couldn't be loaded or saved. Try again.",
    description: "Generic failure",
  },
  loading: {
    id: "corporateTax.rates.loading",
    defaultMessage: "Loading the rates…",
    description: "Screen reader status while loading",
  },
  retry: {
    id: "corporateTax.rates.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  consoleCrumb: {
    id: "corporateTax.rates.consoleCrumb",
    defaultMessage: "Corporate tax rates",
    description: "Breadcrumb of the console rates screen",
  },
});
