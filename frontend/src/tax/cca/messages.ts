/** Messages of the CCA schedule (I-03-T20, T21; French in I-03-T24). */
import { defineMessages } from "@/i18n";

export const ccaMessages = defineMessages({
  emptyHeading: {
    id: "cca.schedule.emptyHeading",
    defaultMessage: "CCA schedule — tax year {year, number, ::group-off}",
    description: "Heading of the CCA page for a tax year that has no schedule yet",
  },
  yearNav: {
    id: "cca.schedule.yearNav",
    defaultMessage: "Other tax years",
    description: "Accessible name of the previous / next tax year links on the CCA page",
  },
  emptyBody: {
    id: "cca.schedule.emptyBody",
    defaultMessage:
      "The schedule is built from the fixed-asset register: it appears once an asset with a CCA class is added or disposed of in this tax year, or a balance is carried from the year before.",
    description: "CCA page, year with no schedule: how a schedule starts",
  },
  emptyAction: {
    id: "cca.schedule.emptyAction",
    defaultMessage: "Open fixed assets",
    description: "CCA page, year with no schedule: link to the fixed-asset register",
  },
  title: {
    id: "cca.schedule.title",
    defaultMessage: "CCA schedule — tax year ending {date}",
    description: "Heading of the CCA schedule (Schedule 8 equivalent, I-03); date = the year end",
  },
  intro: {
    id: "cca.schedule.intro",
    defaultMessage:
      "Choose how much capital cost allowance to claim for each class, from 0 to the maximum. The claim posts to the tax book only.",
    description: "One sentence under the heading of the CCA schedule",
  },
  year: {
    id: "cca.schedule.year",
    defaultMessage: "Tax year {start} – {end} ({days, plural, one {# day} other {# days}})",
    description: "The tax year's dates and length under the heading",
  },
  shortYear: {
    id: "cca.schedule.shortYear",
    defaultMessage: "Short tax year: the maximum CCA is pro-rated by {fraction}.",
    description: "Note on a short (first) tax year; fraction like 184/365",
  },
  exportPdf: {
    id: "cca.schedule.exportPdf",
    defaultMessage: "Export PDF",
    description: "Link: download the Schedule 8 as PDF",
  },
  exportXlsx: {
    id: "cca.schedule.exportXlsx",
    defaultMessage: "Export XLSX",
    description: "Link: download the Schedule 8 as an Excel workbook",
  },
  previousYear: {
    id: "cca.schedule.previousYear",
    defaultMessage: "Previous tax year",
    description: "Link/button to the CCA schedule of the year before",
  },
  nextYear: {
    id: "cca.schedule.nextYear",
    defaultMessage: "Next tax year",
    description: "Link/button to the CCA schedule of the year after",
  },
  status: {
    id: "cca.schedule.status",
    defaultMessage:
      "{status, select, draft {Draft} posted {Posted} reopened {Reopened} other {{status}}}",
    description: "Status chip of the year's CCA claim (words, not colour only)",
  },
  version: {
    id: "cca.schedule.version",
    defaultMessage: "Version {version}",
    description: "The claim set's version (optimistic locking) next to the status",
  },
  gridCaption: {
    id: "cca.schedule.gridCaption",
    defaultMessage: "CCA by class",
    description: "Caption of the CCA schedule grid",
  },
  colClass: {
    id: "cca.schedule.colClass",
    defaultMessage: "Class",
    description: "Column: CCA class number and description",
  },
  colOpening: {
    id: "cca.schedule.colOpening",
    defaultMessage: "Opening UCC",
    description: "Column: undepreciated capital cost at the start of the year",
  },
  colAdditions: {
    id: "cca.schedule.colAdditions",
    defaultMessage: "Additions",
    description: "Column: capital cost added in the year",
  },
  colDispositions: {
    id: "cca.schedule.colDispositions",
    defaultMessage: "Dispositions",
    description: "Column: proceeds (lesser of proceeds and capital cost) taken out of the class",
  },
  colAdjustments: {
    id: "cca.schedule.colAdjustments",
    defaultMessage: "½-year / AII",
    description: "Column: half-year rule / Accelerated Investment Incentive adjustment",
  },
  colRate: {
    id: "cca.schedule.colRate",
    defaultMessage: "Rate",
    description: "Column: the class's CCA rate",
  },
  rate: {
    id: "cca.schedule.rate",
    defaultMessage: "{rate} %",
    description: "A CCA rate in percent",
  },
  noRate: {
    id: "cca.schedule.noRate",
    defaultMessage: "—",
    description: "Rate cell of a straight-line class (no rate: its term comes from the asset)",
  },
  colMax: {
    id: "cca.schedule.colMax",
    defaultMessage: "Max CCA",
    description: "Column: the most CCA the class allows this year",
  },
  colClaim: {
    id: "cca.schedule.colClaim",
    defaultMessage: "Claim",
    description: "Column: the CCA claimed (the only editable column)",
  },
  colQuick: {
    id: "cca.schedule.colQuick",
    defaultMessage: "Quick claim",
    description: "Column of the 0 / Optimal / Max buttons",
  },
  colClosing: {
    id: "cca.schedule.colClosing",
    defaultMessage: "Closing UCC",
    description: "Column: UCC carried to the next year",
  },
  claimLabel: {
    id: "cca.schedule.claimLabel",
    defaultMessage: "Claim for Class {class_no}",
    description: "Accessible name of a class's claim field",
  },
  claimRange: {
    id: "cca.schedule.claimRange",
    defaultMessage: "Claim between 0.00 and {max}.",
    description: "Inline error under a claim outside 0 … the class maximum",
  },
  claimUnreadable: {
    id: "cca.schedule.claimUnreadable",
    defaultMessage: "Enter an amount, e.g. 1,800.00.",
    description: "Inline error under a claim that isn't an amount",
  },
  quickZero: {
    id: "cca.schedule.quickZero",
    defaultMessage: "0",
    description: "Quick button: claim nothing for the class",
  },
  quickZeroLabel: {
    id: "cca.schedule.quickZeroLabel",
    defaultMessage: "0 — no claim for Class {class_no}",
    description: "Accessible name of the 0 quick button",
  },
  quickOptimal: {
    id: "cca.schedule.quickOptimal",
    defaultMessage: "Optimal",
    description: "Quick button: claim what brings net income for tax to 0",
  },
  quickOptimalLabel: {
    id: "cca.schedule.quickOptimalLabel",
    defaultMessage: "Optimal claim for Class {class_no}",
    description: "Accessible name of the Optimal quick button",
  },
  quickMax: {
    id: "cca.schedule.quickMax",
    defaultMessage: "Max",
    description: "Quick button: claim the class maximum",
  },
  quickMaxLabel: {
    id: "cca.schedule.quickMaxLabel",
    defaultMessage: "Max claim for Class {class_no}",
    description: "Accessible name of the Max quick button",
  },
  total: {
    id: "cca.schedule.total",
    defaultMessage: "Total",
    description: "Totals row of the CCA grid",
  },
  recaptureNote: {
    id: "cca.schedule.recaptureNote",
    defaultMessage: "Recapture {recapture} · Terminal loss {terminal}",
    description: "Line under the grid with the year's recapture and terminal loss",
  },
  empty: {
    id: "cca.schedule.empty",
    defaultMessage:
      "No CCA classes for this tax year yet. Classes appear when assets are registered or opening UCC is entered at conversion.",
    description: "Empty state of the CCA schedule",
  },
  impactHeading: {
    id: "cca.impact.heading",
    defaultMessage: "Effect on net income for tax",
    description: "Heading of the impact panel",
  },
  impactNote: {
    id: "cca.impact.note",
    defaultMessage: "Tax book · updates as you type",
    description: "Small line under the impact panel heading",
  },
  niBefore: {
    id: "cca.impact.niBefore",
    defaultMessage: "Net income before CCA",
    description: "Impact panel: net income for tax before the CCA claim",
  },
  claimed: {
    id: "cca.impact.claimed",
    defaultMessage: "CCA claimed",
    description: "Impact panel: total claim",
  },
  niAfter: {
    id: "cca.impact.niAfter",
    defaultMessage: "Net income after CCA",
    description: "Impact panel: net income for tax after the claim",
  },
  lossCreated: {
    id: "cca.impact.lossCreated",
    defaultMessage: "Non-capital loss created",
    description: "Impact panel: the loss the claim creates (the year had none before)",
  },
  lossIncreased: {
    id: "cca.impact.lossIncreased",
    defaultMessage: "Loss increased by",
    description: "Impact panel: how much the claim adds to the year's loss",
  },
  maxEvenIfLoss: {
    id: "cca.impact.maxEvenIfLoss",
    defaultMessage: "Claim maximum even if it creates or increases a loss",
    description: "Toggle: set every claim to its class maximum",
  },
  createsLoss: {
    id: "cca.impact.createsLoss",
    defaultMessage: "Creates a non-capital loss of {amount} carried forward.",
    description: "Consequence sentence: the claim creates a loss (amount like 1,300.00)",
  },
  increasesLoss: {
    id: "cca.impact.increasesLoss",
    defaultMessage: "Increases the non-capital loss by {amount} (to {total}).",
    description: "Consequence sentence: the year already had a loss and the claim adds to it",
  },
  noLossKept: {
    id: "cca.impact.noLossKept",
    defaultMessage: "No loss: {amount} of CCA stays in the pools for next year.",
    description: "Consequence sentence: no loss, part of the maximum is not claimed",
  },
  noLoss: {
    id: "cca.impact.noLoss",
    defaultMessage: "No loss.",
    description: "Consequence sentence: no loss and the whole maximum is claimed",
  },
  carryForward: {
    id: "cca.impact.carryForward",
    defaultMessage: "Loss carried forward",
    description: "Impact panel: non-capital loss carried forward",
  },
  uccCarried: {
    id: "cca.impact.uccCarried",
    defaultMessage: "CCA left in the pools",
    description: "Impact panel: maximum CCA not claimed this year (stays in UCC)",
  },
  applyOptimal: {
    id: "cca.impact.applyOptimal",
    defaultMessage: "Apply optimal to all classes",
    description: "Button in the impact panel: fill every claim with the optimal amount",
  },
  save: {
    id: "cca.schedule.save",
    defaultMessage: "Save claims",
    description: "Button: save the typed claims",
  },
  saving: {
    id: "cca.schedule.saving",
    defaultMessage: "Saving…",
    description: "Save button while saving",
  },
  saved: {
    id: "cca.schedule.saved",
    defaultMessage: "Claims saved (version {version}).",
    description: "Status line after saving the claims",
  },
  unsaved: {
    id: "cca.schedule.unsaved",
    defaultMessage: "Unsaved changes",
    description: "Hint next to Save while claims were typed but not saved",
  },
  post: {
    id: "cca.schedule.post",
    defaultMessage: "Post claim… {amount}",
    description: "Button opening the posting confirmation, with the total claim",
  },
  postTitle: {
    id: "cca.post.title",
    defaultMessage: "Post the CCA claim to the tax book",
    description: "Title of the posting confirmation dialog",
  },
  postBody: {
    id: "cca.post.body",
    defaultMessage:
      "One tax-adjustment journal dated {date}: Dr Capital cost allowance (tax book) / Cr Accumulated CCA (tax book), {amount}. Book amortization in the tax book, if any, is taken out.",
    description: "Body of the posting confirmation dialog",
  },
  accountingUnchanged: {
    id: "cca.post.accountingUnchanged",
    defaultMessage:
      "✓ Accounting book unchanged — its trial balance and profit and loss stay the same.",
    description: "Reassurance line in the posting dialog",
  },
  confirmPost: {
    id: "cca.post.confirm",
    defaultMessage: "Post claim {amount}",
    description: "Confirm button of the posting dialog",
  },
  posting: {
    id: "cca.post.posting",
    defaultMessage: "Posting…",
    description: "Confirm button while posting",
  },
  posted: {
    id: "cca.post.posted",
    defaultMessage: "Posted {journal} — {amount}",
    description: "Status line after the claim posted",
  },
  postedInfo: {
    id: "cca.schedule.postedInfo",
    defaultMessage:
      "Posted as {journal} on {date}. The claims are read-only; reopen to change them.",
    description: "Line on a posted CCA claim",
  },
  reopen: {
    id: "cca.reopen.open",
    defaultMessage: "Reopen…",
    description: "Button opening the reopen dialog",
  },
  reopenTitle: {
    id: "cca.reopen.title",
    defaultMessage: "Reopen the CCA claim",
    description: "Title of the reopen dialog",
  },
  reopenBody: {
    id: "cca.reopen.body",
    defaultMessage:
      "The tax-adjustment journal {journal} is reversed (never edited or deleted), the loss carry-forward is removed and the claims become editable. The corporate tax computation is marked out of date.",
    description: "Body of the reopen dialog",
  },
  reason: {
    id: "cca.reopen.reason",
    defaultMessage: "Reason",
    description: "Label of the reopen reason",
  },
  reasonHint: {
    id: "cca.reopen.reasonHint",
    defaultMessage: "Required, 10 characters at least. Kept in the audit log with your name.",
    description: "Hint under the reopen reason",
  },
  confirmReopen: {
    id: "cca.reopen.confirm",
    defaultMessage: "Reopen and reverse",
    description: "Confirm button of the reopen dialog",
  },
  reopened: {
    id: "cca.reopen.done",
    defaultMessage: "Reopened: {journal} reversed by {reversal}.",
    description: "Status line after reopening",
  },
  viewJournal: {
    id: "cca.schedule.viewJournal",
    defaultMessage: "View journal",
    description: "Link to the posted journal",
  },
  cancel: {
    id: "cca.schedule.cancel",
    defaultMessage: "Cancel",
    description: "Cancel button of the dialogs",
  },
  close: {
    id: "cca.schedule.close",
    defaultMessage: "Close",
    description: "Close button of the dialogs",
  },
  conflict: {
    id: "cca.schedule.conflict",
    defaultMessage: "Reload",
    description: "Button shown with a version conflict: load the latest claims",
  },
  loading: {
    id: "cca.schedule.loading",
    defaultMessage: "Loading the CCA schedule…",
    description: "Loading state of the CCA schedule",
  },
  failed: {
    id: "cca.schedule.failed",
    defaultMessage: "The CCA schedule couldn't be loaded.",
    description: "Error state of the CCA schedule",
  },
  retry: {
    id: "cca.schedule.retry",
    defaultMessage: "Try again",
    description: "Retry button of the error state",
  },
  notFound: {
    id: "cca.schedule.notFound",
    defaultMessage: "There is no CCA schedule for the tax year {year}.",
    description: "Shown when the API answers 404 for the year",
  },
});
