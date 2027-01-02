/** Messages of the corporate tax computation (G-08-T15 … T17; French in G-08-T21). */
import { defineMessages } from "@/i18n";

export const corporateMessages = defineMessages({
  title: {
    id: "corporateTax.title",
    defaultMessage: "Corporate tax — tax year ending {date}",
    description: "Heading of the corporate tax computation (G-08); date = the year end",
  },
  yearTitle: {
    id: "corporateTax.yearTitle",
    defaultMessage: "Corporate tax {year}",
    description: "Heading when the year has nothing to compute; year = four digits",
  },
  intro: {
    id: "corporateTax.intro",
    defaultMessage: "The corporate income tax of the year, step by step, from the tax book.",
    description: "One sentence under the heading",
  },
  year: {
    id: "corporateTax.year",
    defaultMessage: "Tax year {start} – {end} ({days, plural, one {# day} other {# days}})",
    description: "The tax year's dates and length",
  },
  shortYear: {
    id: "corporateTax.shortYear",
    defaultMessage: "Short tax year: business limits are pro-rated by {fraction}.",
    description: "Note on a short tax year; fraction like 184/365",
  },
  estimate: {
    id: "corporateTax.estimate",
    defaultMessage: "Estimate for accountant review",
    description: "Label of a computation nobody confirmed yet (software, not tax advice)",
  },
  confirmedBy: {
    id: "corporateTax.confirmedBy",
    defaultMessage: "Confirmed by {name} on {date}",
    description: "Label of a confirmed computation",
  },
  versionLine: {
    id: "corporateTax.versionLine",
    defaultMessage: "Version {number} ({status}) · computed {date} by {name}",
    description: "Version, status, when and who computed it",
  },
  statusDraft: {
    id: "corporateTax.statusDraft",
    defaultMessage: "draft",
    description: "Version status, lower case in a sentence",
  },
  statusConfirmed: {
    id: "corporateTax.statusConfirmed",
    defaultMessage: "confirmed",
    description: "Version status, lower case in a sentence",
  },
  previousYear: {
    id: "corporateTax.previousYear",
    defaultMessage: "Previous tax year",
    description: "Link to the year before",
  },
  nextYear: {
    id: "corporateTax.nextYear",
    defaultMessage: "Next tax year",
    description: "Link to the year after",
  },
  recompute: {
    id: "corporateTax.recompute",
    defaultMessage: "Recompute",
    description: "Button: compute the year again",
  },
  computing: {
    id: "corporateTax.computing",
    defaultMessage: "Computing…",
    description: "Busy label of Recompute / Compute",
  },
  compute: {
    id: "corporateTax.compute",
    defaultMessage: "Compute",
    description: "Button: compute a year never computed",
  },
  notComputed: {
    id: "corporateTax.notComputed",
    defaultMessage: "The {year} corporate tax hasn't been computed yet.",
    description: "Empty state before the first computation",
  },
  notFound: {
    id: "corporateTax.notFound",
    defaultMessage:
      "There is nothing to compute for the tax year {year}: no postings in that year.",
    description: "404: a year Numo9 knows nothing about",
  },
  failed: {
    id: "corporateTax.failed",
    defaultMessage: "The corporate tax couldn't be loaded or saved. Try again.",
    description: "Generic failure",
  },
  retry: {
    id: "corporateTax.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "corporateTax.loading",
    defaultMessage: "Loading the corporate tax computation…",
    description: "Screen reader status while loading",
  },
  staleTitle: {
    id: "corporateTax.staleTitle",
    defaultMessage: "Out of date — the books changed after version {number}.",
    description: "Banner title when the computation is stale",
  },
  staleLedger: {
    id: "corporateTax.staleLedger",
    defaultMessage: "Journals were posted, reversed or changed.",
    description: "Stale reason: the ledger moved",
  },
  staleCca: {
    id: "corporateTax.staleCca",
    defaultMessage: "The CCA claim was saved, posted or reopened.",
    description: "Stale reason: the CCA claim moved",
  },
  staleMarked: {
    id: "corporateTax.staleMarked",
    defaultMessage: "The tax profile or the instalments paid changed.",
    description: "Stale reason: an input changed",
  },
  inputs: {
    id: "corporateTax.inputs",
    defaultMessage: "Inputs",
    description: "Label before the input chips",
  },
  chipCcpc: {
    id: "corporateTax.chipCcpc",
    defaultMessage: "CCPC: {value, select, yes {Yes} other {No}}",
    description: "Input chip: Canadian-controlled private corporation",
  },
  chipShare: {
    id: "corporateTax.chipShare",
    defaultMessage: "Business limit share {share} %",
    description: "Input chip: share of the business limit",
  },
  chipReduction: {
    id: "corporateTax.chipReduction",
    defaultMessage: "Limit reduction {reduction} %",
    description: "Input chip: taxable capital / passive income reduction",
  },
  chipAllocation: {
    id: "corporateTax.chipAllocation",
    defaultMessage: "{province} {percent} %",
    description: "Input chip: one province of permanent establishment",
  },
  chipPaid: {
    id: "corporateTax.chipPaid",
    defaultMessage: "Instalments paid {amount}",
    description: "Input chip: instalments and credits paid",
  },
  lossToApply: {
    id: "corporateTax.lossToApply",
    defaultMessage: "Loss to apply",
    description: "Label of the loss-to-apply field",
  },
  lossHint: {
    id: "corporateTax.lossHint",
    defaultMessage: "Empty = the most that can be applied ({maximum}).",
    description: "Hint under the loss-to-apply field",
  },
  applyLoss: {
    id: "corporateTax.applyLoss",
    defaultMessage: "Apply",
    description: "Button: recompute with the typed loss to apply",
  },
  editProfile: {
    id: "corporateTax.editProfile",
    defaultMessage: "Edit tax profile",
    description: "Button opening the tax profile dialog",
  },
  editPayments: {
    id: "corporateTax.editPayments",
    defaultMessage: "Edit instalments",
    description: "Button opening the instalments dialog",
  },
  step1: {
    id: "corporateTax.step1",
    defaultMessage: "Accounting net income",
    description: "Step 1 label",
  },
  step2: {
    id: "corporateTax.step2",
    defaultMessage: "Schedule 1 adjustments by category",
    description: "Step 2 label",
  },
  step3: {
    id: "corporateTax.step3",
    defaultMessage: "Net income for tax",
    description: "Step 3 label",
  },
  step4: {
    id: "corporateTax.step4",
    defaultMessage: "Non-capital loss applied",
    description: "Step 4 label",
  },
  taxableIncome: {
    id: "corporateTax.taxableIncome",
    defaultMessage: "Taxable income",
    description: "Line after step 4",
  },
  step5: {
    id: "corporateTax.step5",
    defaultMessage: "Federal tax",
    description: "Step 5 label",
  },
  step6: {
    id: "corporateTax.step6",
    defaultMessage: "Provincial tax",
    description: "Step 6 label",
  },
  step7: {
    id: "corporateTax.step7",
    defaultMessage: "Total tax, instalments paid and balance",
    description: "Step 7 label",
  },
  step8: {
    id: "corporateTax.step8",
    defaultMessage: "Next-year instalments",
    description: "Step 8 label",
  },
  numbered: {
    id: "corporateTax.numbered",
    defaultMessage: "{number} · {label}",
    description: "A step's number and label in the waterfall",
  },
  paymentLine: {
    id: "corporateTax.paymentLine",
    defaultMessage: "{date} · {reference}",
    description: "One instalment paid: its date and reference",
  },
  sourcePnl: {
    id: "corporateTax.sourcePnl",
    defaultMessage: "Profit and loss",
    description: "Source link of step 1",
  },
  sourceSchedule1: {
    id: "corporateTax.sourceSchedule1",
    defaultMessage: "Schedule 1 reconciliation",
    description: "Source link of steps 2 and 3",
  },
  sourceJournal: {
    id: "corporateTax.sourceJournal",
    defaultMessage: "Journal {number}",
    description: "Link to a journal behind a Schedule 1 line",
  },
  sourceLosses: {
    id: "corporateTax.sourceLosses",
    defaultMessage: "Loss carry-forwards",
    description: "Source link of step 4 (on the CCA screen)",
  },
  sourceRates: {
    id: "corporateTax.sourceRates",
    defaultMessage: "Rates",
    description: "Source link of steps 5 and 6",
  },
  addition: {
    id: "corporateTax.addition",
    defaultMessage: "Addition · line {line} {label}",
    description: "A Schedule 1 addition",
  },
  deduction: {
    id: "corporateTax.deduction",
    defaultMessage: "Deduction · line {line} {label}",
    description: "A Schedule 1 deduction",
  },
  ccaPending: {
    id: "corporateTax.ccaPending",
    defaultMessage: "Not posted yet",
    description: "Tag on the CCA claim deduction that isn't posted",
  },
  noAdjustments: {
    id: "corporateTax.noAdjustments",
    defaultMessage: "No book-tax differences this year.",
    description: "Step 2 empty",
  },
  lossFrom: {
    id: "corporateTax.lossFrom",
    defaultMessage: "{year} loss (remaining {remaining}, usable until {last})",
    description: "An available loss carried forward",
  },
  lossApplied: {
    id: "corporateTax.lossApplied",
    defaultMessage: "Applied {amount}",
    description: "Applied from one loss year",
  },
  lossYear: {
    id: "corporateTax.lossYear",
    defaultMessage: "Loss year: a non-capital loss of {amount} is carried forward; no tax.",
    description: "Step 4 in a loss year",
  },
  noLosses: {
    id: "corporateTax.noLosses",
    defaultMessage: "No losses carried forward.",
    description: "Step 4 without losses",
  },
  expiredLosses: {
    id: "corporateTax.expiredLosses",
    defaultMessage: "Expired: {years}",
    description: "Expired loss years",
  },
  smallBusiness: {
    id: "corporateTax.smallBusiness",
    defaultMessage: "Small business {income} × {rate} %",
    description: "Small business part of a tax",
  },
  general: {
    id: "corporateTax.general",
    defaultMessage: "General {income} × {rate} %",
    description: "General-rate part of a tax",
  },
  limitLine: {
    id: "corporateTax.limitLine",
    defaultMessage:
      "Business limit {limit} (data limit {base} × share {share} % × (1 − {reduction} %) × {fraction})",
    description: "How the business limit was worked out",
  },
  notCcpc: {
    id: "corporateTax.notCcpc",
    defaultMessage: "Not a CCPC: no small business deduction.",
    description: "Step 5 for a non-CCPC",
  },
  rateChange: {
    id: "corporateTax.rateChange",
    defaultMessage: "{rate} % from {start} to {end} ({days} days)",
    description: "One segment of a rate that changes in the year",
  },
  province: {
    id: "corporateTax.province",
    defaultMessage: "{province} — {percent} % of taxable income ({income})",
    description: "Heading of one province in step 6",
  },
  totalTax: {
    id: "corporateTax.totalTax",
    defaultMessage: "Total tax",
    description: "Line of step 7",
  },
  paid: {
    id: "corporateTax.paid",
    defaultMessage: "Instalments and credits paid",
    description: "Line of step 7",
  },
  owing: {
    id: "corporateTax.owing",
    defaultMessage: "Balance owing, due {date}",
    description: "Line of step 7 when tax is owing",
  },
  refund: {
    id: "corporateTax.refund",
    defaultMessage: "Refund",
    description: "Line of step 7 when paid more than the tax",
  },
  nil: {
    id: "corporateTax.nil",
    defaultMessage: "Nothing owing",
    description: "Line of step 7 when paid exactly",
  },
  noInstalments: {
    id: "corporateTax.noInstalments",
    defaultMessage: "No instalments needed next year (total tax at or below {threshold}).",
    description: "Step 8 when none are required",
  },
  instalmentsQuarterly: {
    id: "corporateTax.instalmentsQuarterly",
    defaultMessage: "Quarterly, {count} × about {amount}",
    description: "Step 8 summary, quarterly",
  },
  instalmentsMonthly: {
    id: "corporateTax.instalmentsMonthly",
    defaultMessage: "Monthly, {count} × about {amount}",
    description: "Step 8 summary, monthly",
  },
  dueOn: {
    id: "corporateTax.dueOn",
    defaultMessage: "Due {date}",
    description: "One instalment due date",
  },
  summary: {
    id: "corporateTax.summary",
    defaultMessage: "Summary",
    description: "Heading of the side summary",
  },
  federalShort: {
    id: "corporateTax.federalShort",
    defaultMessage: "Federal",
    description: "Summary line",
  },
  profileTitle: {
    id: "corporateTax.profileTitle",
    defaultMessage: "Tax profile",
    description: "Title of the tax profile dialog",
  },
  ccpcLabel: {
    id: "corporateTax.ccpcLabel",
    defaultMessage: "Canadian-controlled private corporation (CCPC)",
    description: "Switch in the profile dialog",
  },
  shareLabel: {
    id: "corporateTax.shareLabel",
    defaultMessage: "Share of the business limit (%)",
    description: "Field in the profile dialog",
  },
  reductionLabel: {
    id: "corporateTax.reductionLabel",
    defaultMessage: "Business limit reduction (%)",
    description: "Field in the profile dialog",
  },
  noteLabel: {
    id: "corporateTax.noteLabel",
    defaultMessage: "Associated group note",
    description: "Field in the profile dialog",
  },
  allocationsLabel: {
    id: "corporateTax.allocationsLabel",
    defaultMessage: "Provinces of permanent establishment",
    description: "Group label in the profile dialog",
  },
  provinceLabel: {
    id: "corporateTax.provinceLabel",
    defaultMessage: "Province {index}",
    description: "Accessible label of a province select",
  },
  percentLabel: {
    id: "corporateTax.percentLabel",
    defaultMessage: "Allocation % for province {index}",
    description: "Accessible label of an allocation field",
  },
  addProvince: {
    id: "corporateTax.addProvince",
    defaultMessage: "Add province",
    description: "Button in the profile dialog",
  },
  removeProvince: {
    id: "corporateTax.removeProvince",
    defaultMessage: "Remove province {index}",
    description: "Button in the profile dialog",
  },
  allocationTotal: {
    id: "corporateTax.allocationTotal",
    defaultMessage: "Total {total} %",
    description: "Running total of the allocations",
  },
  allocationMustTotal: {
    id: "corporateTax.allocationMustTotal",
    defaultMessage: "Allocation must total 100 % (now {total} %).",
    description: "Client-side check of the allocations",
  },
  saveProfile: {
    id: "corporateTax.saveProfile",
    defaultMessage: "Save and recompute",
    description: "Primary button of the profile dialog",
  },
  paymentsTitle: {
    id: "corporateTax.paymentsTitle",
    defaultMessage: "Instalments and credits paid",
    description: "Title of the instalments dialog",
  },
  paymentsNote: {
    id: "corporateTax.paymentsNote",
    defaultMessage: "Manual entries until tax payments feed them.",
    description: "Note in the instalments dialog",
  },
  paidOn: {
    id: "corporateTax.paidOn",
    defaultMessage: "Paid on",
    description: "Column / field",
  },
  reference: {
    id: "corporateTax.reference",
    defaultMessage: "Reference",
    description: "Column / field",
  },
  amount: {
    id: "corporateTax.amount",
    defaultMessage: "Amount",
    description: "Column / field",
  },
  addPayment: {
    id: "corporateTax.addPayment",
    defaultMessage: "Add payment",
    description: "Button in the instalments dialog",
  },
  removePayment: {
    id: "corporateTax.removePayment",
    defaultMessage: "Remove payment of {amount} on {date}",
    description: "Button in the instalments dialog",
  },
  noPayments: {
    id: "corporateTax.noPayments",
    defaultMessage: "No instalments entered.",
    description: "Empty instalments list",
  },
  close: {
    id: "corporateTax.close",
    defaultMessage: "Close",
    description: "Close button of a dialog",
  },
  cancel: {
    id: "corporateTax.cancel",
    defaultMessage: "Cancel",
    description: "Cancel button",
  },
  saved: {
    id: "corporateTax.saved",
    defaultMessage: "Computed: version {number}.",
    description: "Status after a compute",
  },
  versions: {
    id: "corporateTax.versions",
    defaultMessage: "Versions",
    description: "Button: show the versions and what changed",
  },
  versionsTitle: {
    id: "corporateTax.versionsTitle",
    defaultMessage: "Versions",
    description: "Heading of the versions panel",
  },
  versionItem: {
    id: "corporateTax.versionItem",
    defaultMessage: "Version {number} · {date}",
    description: "One version in the list",
  },
  versionComputedBy: {
    id: "corporateTax.versionComputedBy",
    defaultMessage: "computed by {name}",
    description: "Who computed a version",
  },
  versionConfirmedBy: {
    id: "corporateTax.versionConfirmedBy",
    defaultMessage: "confirmed by {name}",
    description: "Who confirmed a version",
  },
  compare: {
    id: "corporateTax.compare",
    defaultMessage: "What changed — version {from} → version {to}",
    description: "Heading of the diff",
  },
  compareFirst: {
    id: "corporateTax.compareFirst",
    defaultMessage: "What version {to} contains (nothing confirmed before)",
    description: "Heading of the diff with no earlier version",
  },
  colStep: {
    id: "corporateTax.colStep",
    defaultMessage: "Step",
    description: "Diff column",
  },
  colOld: {
    id: "corporateTax.colOld",
    defaultMessage: "Version {number}",
    description: "Diff column: the old version",
  },
  colNew: {
    id: "corporateTax.colNew",
    defaultMessage: "Version {number}",
    description: "Diff column: the new version",
  },
  colChange: {
    id: "corporateTax.colChange",
    defaultMessage: "Change",
    description: "Diff column",
  },
  noChanges: {
    id: "corporateTax.noChanges",
    defaultMessage: "No figure changed.",
    description: "Diff without changes",
  },
  inputsChanged: {
    id: "corporateTax.inputsChanged",
    defaultMessage: "Inputs changed: {names}",
    description: "Which inputs changed between the versions",
  },
  inputProfile: {
    id: "corporateTax.inputProfile",
    defaultMessage: "tax profile",
    description: "Input name in the diff",
  },
  inputLoss: {
    id: "corporateTax.inputLoss",
    defaultMessage: "loss to apply",
    description: "Input name in the diff",
  },
  inputPayments: {
    id: "corporateTax.inputPayments",
    defaultMessage: "instalments paid",
    description: "Input name in the diff",
  },
  inputLosses: {
    id: "corporateTax.inputLosses",
    defaultMessage: "losses available",
    description: "Input name in the diff",
  },
  inputRates: {
    id: "corporateTax.inputRates",
    defaultMessage: "rates",
    description: "Input name in the diff",
  },
  inputCca: {
    id: "corporateTax.inputCca",
    defaultMessage: "CCA claim",
    description: "Input name in the diff",
  },
  confirm: {
    id: "corporateTax.confirm",
    defaultMessage: "Confirm…",
    description: "Button opening the confirm dialog",
  },
  confirmStale: {
    id: "corporateTax.confirmStale",
    defaultMessage: "Recompute before confirming: the books changed.",
    description: "Hint when the computation is stale",
  },
  confirmTitle: {
    id: "corporateTax.confirmTitle",
    defaultMessage: "Confirm the {year} corporate tax computation",
    description: "Title of the confirm dialog",
  },
  confirmHeader: {
    id: "corporateTax.confirmHeader",
    defaultMessage: "Version {number} · total tax {total} · previously confirmed {previous}",
    description: "Header of the confirm dialog",
  },
  journalHeading: {
    id: "corporateTax.journalHeading",
    defaultMessage: "Provision journal (accounting book) · dated {date} · journal type Adjusting",
    description: "Heading of the journal preview",
  },
  colAccount: {
    id: "corporateTax.colAccount",
    defaultMessage: "Account",
    description: "Journal preview column",
  },
  colCategory: {
    id: "corporateTax.colCategory",
    defaultMessage: "Category",
    description: "Journal preview column",
  },
  colDebit: {
    id: "corporateTax.colDebit",
    defaultMessage: "Debit",
    description: "Journal preview column",
  },
  colCredit: {
    id: "corporateTax.colCredit",
    defaultMessage: "Credit",
    description: "Journal preview column",
  },
  categoryProvision: {
    id: "corporateTax.categoryProvision",
    defaultMessage: "101 Provision for income taxes",
    description: "Schedule 1 category of the provision line",
  },
  totals: {
    id: "corporateTax.totals",
    defaultMessage: "Totals",
    description: "Journal preview totals row",
  },
  taxBookUnchanged: {
    id: "corporateTax.taxBookUnchanged",
    defaultMessage:
      "Tax book unchanged — the provision is in the accounting book only (added back on Schedule 1, line 101).",
    description: "Sentence in the confirm dialog",
  },
  postsNothing: {
    id: "corporateTax.postsNothing",
    defaultMessage: "The total tax is the same as the confirmed version: nothing is posted.",
    description: "Confirm dialog when the difference is zero",
  },
  accountsMissing: {
    id: "corporateTax.accountsMissing",
    defaultMessage: "Choose the income tax expense and payable accounts in the tax profile first.",
    description: "Confirm dialog without accounts",
  },
  reconfirmNote: {
    id: "corporateTax.reconfirmNote",
    defaultMessage: "Reconfirming posts only the difference from the last confirmed version.",
    description: "Note in the confirm dialog",
  },
  attestTitle: {
    id: "corporateTax.attestTitle",
    defaultMessage: "Accountant confirmation",
    description: "Heading of the attestation box",
  },
  attestText: {
    id: "corporateTax.attestText",
    defaultMessage:
      "Numo9 provides software, not tax advice. By confirming, you as the accountant accept this computation; it stops being an estimate. Your name, the time and the version are recorded in the audit log.",
    description: "Attestation text",
  },
  attest: {
    id: "corporateTax.attest",
    defaultMessage: "I reviewed the computation and its inputs.",
    description: "Checkbox the accountant ticks",
  },
  confirmPost: {
    id: "corporateTax.confirmPost",
    defaultMessage: "Confirm and post {amount}",
    description: "Primary button of the confirm dialog",
  },
  confirmOnly: {
    id: "corporateTax.confirmOnly",
    defaultMessage: "Confirm (nothing to post)",
    description: "Primary button when nothing is posted",
  },
  confirming: {
    id: "corporateTax.confirming",
    defaultMessage: "Confirming…",
    description: "Busy label",
  },
  confirmed: {
    id: "corporateTax.confirmed",
    defaultMessage: "Version {number} confirmed.",
    description: "Status after confirming",
  },
  viewJournal: {
    id: "corporateTax.viewJournal",
    defaultMessage: "View journal",
    description: "Link to the posted provision journal",
  },
  accountLine: {
    id: "corporateTax.accountLine",
    defaultMessage: "{code} {name}",
    description: "An account in the journal preview: code and name",
  },
  none: {
    id: "corporateTax.none",
    defaultMessage: "—",
    description: "Empty cell (no account / no category)",
  },
});
