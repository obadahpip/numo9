/** Messages of the depreciation run wizard (I-02-T12; French in I-02-T15). */
import { defineMessages } from "@/i18n";

export const runMessages = defineMessages({
  title: {
    id: "depreciation.run.title",
    defaultMessage: "Depreciation runs",
    description: "Heading of the depreciation runs page (Fixed assets, I-02)",
  },
  intro: {
    id: "depreciation.run.intro",
    defaultMessage:
      "Choose a month end, check every asset's amortization, then post one journal to the accounting book.",
    description: "One sentence under the heading of the depreciation runs page",
  },
  lastRun: {
    id: "depreciation.run.lastRun",
    defaultMessage: "Last run: {date} · {journal}",
    description: "Badge with the period end and journal number of the latest posted run",
  },
  noRun: {
    id: "depreciation.run.noRun",
    defaultMessage: "No run yet",
    description: "Badge when no depreciation run has been posted",
  },
  steps: {
    id: "depreciation.run.steps",
    defaultMessage: "Steps",
    description: "Accessible name of the wizard's step list",
  },
  stepPeriod: {
    id: "depreciation.run.stepPeriod",
    defaultMessage: "1 Period",
    description: "Wizard step 1: choose the period end",
  },
  stepPreview: {
    id: "depreciation.run.stepPreview",
    defaultMessage: "2 Preview",
    description: "Wizard step 2: check the charges",
  },
  stepPost: {
    id: "depreciation.run.stepPost",
    defaultMessage: "3 Post",
    description: "Wizard step 3: post the journal",
  },
  stepDone: {
    id: "depreciation.run.stepDone",
    defaultMessage: "{label} ✓",
    description: "A wizard step already done",
  },
  accountPair: {
    id: "depreciation.run.accountPair",
    defaultMessage: "{expense} / {accum}",
    description: "Expense and accumulated-amortization account codes of an asset type",
  },
  done: {
    id: "depreciation.run.done",
    defaultMessage: "✓ {text}",
    description: "Success line (posted, rolled back)",
  },
  refused: {
    id: "depreciation.run.refused",
    defaultMessage: "✕ {text}",
    description: "Refusal line: the API's message",
  },
  reversedBy: {
    id: "depreciation.run.reversedBy",
    defaultMessage: " ↺ ",
    description: "Between a run's journal and the journal that reversed it",
  },
  periodEnd: {
    id: "depreciation.run.periodEnd",
    defaultMessage: "Run depreciation to",
    description: "Label of the period-end date field",
  },
  periodHint: {
    id: "depreciation.run.periodHint",
    defaultMessage:
      "A month end; defaults to the last one. Assets registered late are caught up month by month.",
    description: "Help text under the period-end field",
  },
  preview: {
    id: "depreciation.run.preview",
    defaultMessage: "Preview",
    description: "Button: compute the run's charges without posting",
  },
  previewing: {
    id: "depreciation.run.previewing",
    defaultMessage: "Working out every asset's charge…",
    description: "Live text while the preview loads",
  },
  previewHeading: {
    id: "depreciation.run.previewHeading",
    defaultMessage:
      "Preview to {date} · {count, plural, one {# asset} other {# assets}} · nothing is posted yet",
    description: "Heading of the preview step",
  },
  catchUp: {
    id: "depreciation.run.catchUp",
    defaultMessage:
      "{count, plural, one {# asset is caught up} other {# assets are caught up}} over several months.",
    description: "Note under the preview heading when some assets include catch-up months",
  },
  skipped: {
    id: "depreciation.run.skipped",
    defaultMessage: "{number} can't be calculated: {missing}.",
    description: "An asset left out of the run because fields are missing",
  },
  nothing: {
    id: "depreciation.run.nothing",
    defaultMessage: "No registered asset has amortization to post to {date}.",
    description: "Preview with no charge",
  },
  byType: {
    id: "depreciation.run.byType",
    defaultMessage: "Totals by asset type",
    description: "Caption of the totals-by-type table",
  },
  colType: {
    id: "depreciation.run.colType",
    defaultMessage: "Asset type",
    description: "Column heading",
  },
  colAssets: {
    id: "depreciation.run.colAssets",
    defaultMessage: "Assets",
    description: "Column heading: number of assets",
  },
  colAccounts: {
    id: "depreciation.run.colAccounts",
    defaultMessage: "Expense / accumulated",
    description: "Column heading: the journal's two accounts of the type",
  },
  colAsset: {
    id: "depreciation.run.colAsset",
    defaultMessage: "Asset",
    description: "Column heading",
  },
  colMonths: {
    id: "depreciation.run.colMonths",
    defaultMessage: "Months",
    description: "Column heading: months charged",
  },
  colOpening: {
    id: "depreciation.run.colOpening",
    defaultMessage: "Opening accum.",
    description: "Column heading: accumulated amortization before the run",
  },
  colCharge: {
    id: "depreciation.run.colCharge",
    defaultMessage: "Charge",
    description: "Column heading: the run's amortization",
  },
  colClosing: {
    id: "depreciation.run.colClosing",
    defaultMessage: "Closing accum.",
    description: "Column heading: accumulated amortization after the run",
  },
  colNbv: {
    id: "depreciation.run.colNbv",
    defaultMessage: "Book value",
    description: "Column heading: net book value after the run",
  },
  catchUpBadge: {
    id: "depreciation.run.catchUpBadge",
    defaultMessage: "Catch-up",
    description: "Badge on an asset charged for several earlier months",
  },
  total: {
    id: "depreciation.run.total",
    defaultMessage: "Total",
    description: "Totals row",
  },
  linesCaption: {
    id: "depreciation.run.linesCaption",
    defaultMessage: "Charge per asset",
    description: "Accessible name of the per-asset grid",
  },
  searchAssets: {
    id: "depreciation.run.searchAssets",
    defaultMessage: "Search number or name",
    description: "Search box of the per-asset grid",
  },
  results: {
    id: "depreciation.run.results",
    defaultMessage: "{shown, number} of {total, number} assets",
    description: "Live region after searching the per-asset grid",
  },
  loading: {
    id: "depreciation.run.loading",
    defaultMessage: "Loading depreciation runs",
    description: "Live text while the page loads",
  },
  back: {
    id: "depreciation.run.back",
    defaultMessage: "Back",
    description: "Button: back to the period step",
  },
  post: {
    id: "depreciation.run.post",
    defaultMessage: "Post {amount}",
    description: "Button: post the run's journal",
  },
  posting: {
    id: "depreciation.run.posting",
    defaultMessage: "Posting…",
    description: "Post button while posting",
  },
  postNote: {
    id: "depreciation.run.postNote",
    defaultMessage: "One journal · type Depreciation · Accounting book",
    description: "Note beside the Post button",
  },
  posted: {
    id: "depreciation.run.posted",
    defaultMessage: "Posted {journal} — {amount}",
    description: "Success message after posting",
  },
  viewJournal: {
    id: "depreciation.run.viewJournal",
    defaultMessage: "View journal",
    description: "Link to the posted journal",
  },
  history: {
    id: "depreciation.run.history",
    defaultMessage: "Runs",
    description: "Heading of the run history table",
  },
  historyEmpty: {
    id: "depreciation.run.historyEmpty",
    defaultMessage: "No depreciation run has been posted yet.",
    description: "Run history when empty",
  },
  colPeriod: {
    id: "depreciation.run.colPeriod",
    defaultMessage: "Period end",
    description: "Column heading",
  },
  colStatus: {
    id: "depreciation.run.colStatus",
    defaultMessage: "Status",
    description: "Column heading",
  },
  colJournal: {
    id: "depreciation.run.colJournal",
    defaultMessage: "Journal",
    description: "Column heading",
  },
  colPosted: {
    id: "depreciation.run.colPosted",
    defaultMessage: "Posted",
    description: "Column heading: who and when",
  },
  postedBy: {
    id: "depreciation.run.postedBy",
    defaultMessage: "{date} · {name}",
    description: "When and by whom a run was posted",
  },
  scheduler: {
    id: "depreciation.run.scheduler",
    defaultMessage: "monthly auto-run",
    description: "Who posted a run posted by the scheduler",
  },
  status: {
    id: "depreciation.run.status",
    defaultMessage: "{status, select, posted {Posted} rolled_back {Rolled back} other {Preview}}",
    description: "Status chip of a run",
  },
  rollback: {
    id: "depreciation.run.rollback",
    defaultMessage: "Roll back…",
    description: "Action on the latest posted run",
  },
  rollbackTitle: {
    id: "depreciation.run.rollbackTitle",
    defaultMessage: "Roll back the {date} run?",
    description: "Title of the rollback dialog",
  },
  rollbackBody: {
    id: "depreciation.run.rollbackBody",
    defaultMessage:
      "{journal} ({amount}) is reversed by a new journal dated {date}. Book values go back to what they were before the run.",
    description: "Explanation in the rollback dialog",
  },
  reason: {
    id: "depreciation.run.reason",
    defaultMessage: "Reason (required)",
    description: "Label of the rollback reason",
  },
  reasonHint: {
    id: "depreciation.run.reasonHint",
    defaultMessage: "At least 10 characters. Kept in the audit log with your name.",
    description: "Help text under the rollback reason",
  },
  cancel: {
    id: "depreciation.run.cancel",
    defaultMessage: "Cancel",
    description: "Button: close the dialog",
  },
  close: {
    id: "depreciation.run.close",
    defaultMessage: "Close",
    description: "Accessible name of the dialog's close button",
  },
  confirmRollback: {
    id: "depreciation.run.confirmRollback",
    defaultMessage: "Roll back run",
    description: "Button: confirm the rollback",
  },
  rolledBack: {
    id: "depreciation.run.rolledBack",
    defaultMessage: "The {date} run is rolled back ({journal}).",
    description: "Message after a rollback",
  },
  autoRun: {
    id: "depreciation.run.autoRun",
    defaultMessage: "Post last month's run automatically each month",
    description: "Switch: the monthly auto-run setting",
  },
  autoRunHint: {
    id: "depreciation.run.autoRunHint",
    defaultMessage: "Off by default. Runs that a lock date stops are left for you to post.",
    description: "Help text of the auto-run switch",
  },
  continuity: {
    id: "depreciation.run.continuity",
    defaultMessage: "Continuity report",
    description: "Link to the fixed-asset continuity report",
  },
  failed: {
    id: "depreciation.run.failed",
    defaultMessage: "The depreciation runs couldn't be loaded.",
    description: "Error state of the page",
  },
  retry: {
    id: "depreciation.run.retry",
    defaultMessage: "Retry",
    description: "Retry button",
  },
});
