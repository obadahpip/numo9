import { defineMessages } from "@/i18n";

/** Receipt and bill capture (E-05-T15 … T17): the capture inbox and the split-view review. */
export const cm = defineMessages({
  title: {
    id: "capture.inbox.title",
    defaultMessage: "Capture inbox",
    description: "Page title: receipts and bills read from documents, waiting for review",
  },
  reviewTitle: {
    id: "capture.review.title",
    defaultMessage: "Review receipt",
    description: "Page title of the split-view review of one captured document",
  },
  tabReview: { id: "capture.tab.review", defaultMessage: "To review", description: "Tab" },
  tabFailed: { id: "capture.tab.failed", defaultMessage: "Read failed", description: "Tab" },
  tabReading: { id: "capture.tab.reading", defaultMessage: "Reading", description: "Tab" },
  tabConfirmed: { id: "capture.tab.confirmed", defaultMessage: "Done", description: "Tab" },
  tabDismissed: { id: "capture.tab.dismissed", defaultMessage: "Dismissed", description: "Tab" },
  tabCount: {
    id: "capture.tab.count",
    defaultMessage: "{label} ({count})",
    description: "A tab with its count, e.g. To review (20)",
  },
  loadFailed: {
    id: "capture.loadFailed",
    defaultMessage: "The capture inbox couldn't be loaded.",
    description: "Error state",
  },
  itemFailed: {
    id: "capture.review.loadFailed",
    defaultMessage: "This item couldn't be loaded.",
    description: "Error state of the review screen",
  },
  retry: { id: "capture.retry", defaultMessage: "Try again", description: "Button" },
  emptyTitle: {
    id: "capture.empty.title",
    defaultMessage: "Nothing to review",
    description: "Empty state title of the capture inbox",
  },
  emptyBody: {
    id: "capture.empty.body",
    defaultMessage:
      "Forward receipts and bills to your inbox address — we read them and prefill a draft for you. Nothing is created or posted until you confirm each item.",
    description: "Empty state text",
  },
  emptyResidency: {
    id: "capture.empty.residency",
    defaultMessage:
      "PDF, JPG, PNG, HEIC and TIFF up to 25 MB. Files are read on Numo9's own servers unless your organisation turned on a paid reader.",
    description: "Empty state: accepted files and where they are read",
  },
  addressLabel: {
    id: "capture.empty.address",
    defaultMessage: "Your inbox address",
    description: "Label of the organisation's forwarding email address",
  },
  copy: {
    id: "capture.empty.copy",
    defaultMessage: "Copy",
    description: "Button: copy the address",
  },
  copied: {
    id: "capture.empty.copied",
    defaultMessage: "Address copied.",
    description: "Status after copying",
  },
  openDocuments: {
    id: "capture.empty.documents",
    defaultMessage: "Upload in the documents inbox",
    description: "Link to the documents inbox to upload files",
  },
  colFile: { id: "capture.col.file", defaultMessage: "File", description: "Column" },
  colSupplier: { id: "capture.col.supplier", defaultMessage: "Supplier", description: "Column" },
  colDate: { id: "capture.col.date", defaultMessage: "Date", description: "Column" },
  colTotal: { id: "capture.col.total", defaultMessage: "Total", description: "Column" },
  colConfidence: {
    id: "capture.col.confidence",
    defaultMessage: "Confidence",
    description: "Column: the lowest confidence of the item's fields",
  },
  colStatus: { id: "capture.col.status", defaultMessage: "Status", description: "Column" },
  colSelect: {
    id: "capture.col.select",
    defaultMessage: "Select {name}",
    description: "Checkbox label of a row",
  },
  statusReady: {
    id: "capture.status.ready",
    defaultMessage: "Ready",
    description: "Row status: every field High",
  },
  statusCheck: {
    id: "capture.status.check",
    defaultMessage: "{count, plural, one {Review # field} other {Review # fields}}",
    description: "Row status: fields not High, to review",
  },
  bandHigh: { id: "capture.band.high", defaultMessage: "High", description: "Confidence band" },
  bandMedium: {
    id: "capture.band.medium",
    defaultMessage: "Medium",
    description: "Confidence band",
  },
  bandLow: { id: "capture.band.low", defaultMessage: "Low", description: "Confidence band" },
  bandMissing: {
    id: "capture.band.missing",
    defaultMessage: "Not found",
    description: "Confidence of a field nothing was read for",
  },
  confidenceOf: {
    id: "capture.confidence.label",
    defaultMessage: "Confidence: {band} ({score})",
    description: "Screen-reader text of a confidence dot, e.g. Confidence: Low (0.41)",
  },
  bulkConfirm: {
    id: "capture.batch.confirm",
    defaultMessage:
      "{count, plural, one {Confirm # high-confidence item} other {Confirm # high-confidence items}}",
    description: "Button: bulk confirm the selected all-High items",
  },
  bulkDone: {
    id: "capture.batch.done",
    defaultMessage:
      "{count, plural, one {# draft bill created — nothing posted.} other {# draft bills created — nothing posted.}}",
    description: "Result of a bulk confirm",
  },
  bulkSkipped: {
    id: "capture.batch.skipped",
    defaultMessage: "{count, plural, one {# item left to review.} other {# items left to review.}}",
    description: "Items a bulk confirm skipped",
  },
  keyboardTitle: {
    id: "capture.keys.title",
    defaultMessage: "Keyboard",
    description: "Heading of the shortcut bar",
  },
  keyboardBatch: {
    id: "capture.keys.batch",
    defaultMessage:
      "J next · K previous · Enter open · X select · Shift+A select all high · Shift+Enter confirm selected",
    description: "Shortcut bar of the capture inbox",
  },
  keyboardReview: {
    id: "capture.keys.review",
    defaultMessage:
      "Tab visits low-confidence fields first · Enter confirm · Esc leave a field · J next · K previous",
    description: "Shortcut bar of the review screen",
  },
  counter: {
    id: "capture.review.counter",
    defaultMessage: "{position} of {total} to review",
    description: "Position of the item in the review queue",
  },
  previous: { id: "capture.review.previous", defaultMessage: "Previous", description: "Button" },
  next: { id: "capture.review.next", defaultMessage: "Next", description: "Button" },
  backToInbox: {
    id: "capture.review.back",
    defaultMessage: "Capture inbox",
    description: "Breadcrumb link back to the list",
  },
  viewer: {
    id: "capture.viewer.title",
    defaultMessage: "Document",
    description: "Heading of the document viewer",
  },
  pageImage: {
    id: "capture.viewer.page",
    defaultMessage: "Page {page} of {name}",
    description: "Alternative text of the page image",
  },
  zoomIn: { id: "capture.viewer.zoomIn", defaultMessage: "Zoom in", description: "Button" },
  zoomOut: { id: "capture.viewer.zoomOut", defaultMessage: "Zoom out", description: "Button" },
  zoomLevel: {
    id: "capture.viewer.zoom",
    defaultMessage: "{percent} %",
    description: "Zoom level",
  },
  rotate: { id: "capture.viewer.rotate", defaultMessage: "Rotate", description: "Button" },
  pageOf: {
    id: "capture.viewer.pageOf",
    defaultMessage: "Page {page} of {pages}",
    description: "Page navigation",
  },
  previousPage: {
    id: "capture.viewer.previousPage",
    defaultMessage: "Previous page",
    description: "Button",
  },
  nextPage: { id: "capture.viewer.nextPage", defaultMessage: "Next page", description: "Button" },
  highlight: {
    id: "capture.viewer.highlight",
    defaultMessage: "Where {field} was read",
    description: "Label of the highlighted region of the page",
  },
  createAs: {
    id: "capture.form.createAs",
    defaultMessage: "Create as",
    description: "Choice: what the document becomes",
  },
  kindBill: { id: "capture.kind.bill", defaultMessage: "Bill", description: "Create as" },
  kindExpense: {
    id: "capture.kind.expense",
    defaultMessage: "Expense claim",
    description: "Create as",
  },
  kindAsset: { id: "capture.kind.asset", defaultMessage: "Fixed asset", description: "Create as" },
  fieldSupplier: {
    id: "capture.field.supplier",
    defaultMessage: "Supplier",
    description: "Form field: the supplier contact",
  },
  fieldSupplierName: {
    id: "capture.field.supplierName",
    defaultMessage: "Name on the document",
    description: "Form field: the supplier name as printed",
  },
  fieldInvoiceNumber: {
    id: "capture.field.invoiceNumber",
    defaultMessage: "Supplier invoice no.",
    description: "Form field",
  },
  fieldDate: { id: "capture.field.date", defaultMessage: "Date", description: "Form field" },
  fieldCurrency: {
    id: "capture.field.currency",
    defaultMessage: "Currency",
    description: "Form field",
  },
  fieldSubtotal: {
    id: "capture.field.subtotal",
    defaultMessage: "Subtotal",
    description: "Form field",
  },
  fieldGst: { id: "capture.field.gst", defaultMessage: "GST", description: "Form field" },
  fieldHst: { id: "capture.field.hst", defaultMessage: "HST", description: "Form field" },
  fieldQst: { id: "capture.field.qst", defaultMessage: "QST", description: "Form field" },
  fieldPst: { id: "capture.field.pst", defaultMessage: "PST", description: "Form field" },
  fieldTaxTotal: {
    id: "capture.field.taxTotal",
    defaultMessage: "Tax",
    description: "Form field: total sales tax",
  },
  fieldTotal: { id: "capture.field.total", defaultMessage: "Total", description: "Form field" },
  fieldAccount: {
    id: "capture.field.account",
    defaultMessage: "Account",
    description: "Form field: expense account",
  },
  fieldTaxCode: {
    id: "capture.field.taxCode",
    defaultMessage: "Tax code",
    description: "Form field",
  },
  chooseSupplier: {
    id: "capture.form.chooseSupplier",
    defaultMessage: "Choose a supplier",
    description: "Empty option of the supplier choice",
  },
  createSupplier: {
    id: "capture.form.createSupplier",
    defaultMessage: "Create supplier “{name}”",
    description: "Option: create the supplier read from the document",
  },
  leaveEmpty: {
    id: "capture.form.leaveEmpty",
    defaultMessage: "Choose later on the draft",
    description: "Empty option of account / tax code",
  },
  matchedByBn: {
    id: "capture.form.matchedBn",
    defaultMessage: "Matched by Business Number",
    description: "How the supplier was found",
  },
  matchedByName: {
    id: "capture.form.matchedName",
    defaultMessage: "Matched by name",
    description: "How the supplier was found",
  },
  periodTag: {
    id: "capture.form.period",
    defaultMessage: "Period {period} · tax year {year}",
    description: "Tags set on the file from the document date",
  },
  totalsOk: {
    id: "capture.form.totalsOk",
    defaultMessage: "Subtotal + tax = total ✓",
    description: "Totals cross-check passed",
  },
  totalsMismatch: {
    id: "capture.form.totalsMismatch",
    defaultMessage: "{subtotal} + {tax} ≠ {total}: check the amounts.",
    description: "Totals cross-check failed",
  },
  rule: {
    id: "capture.form.rule",
    defaultMessage:
      "Nothing is created until you confirm. Confirm makes a draft with this file attached — never posted.",
    description: "Reminder under the form",
  },
  confirmBill: {
    id: "capture.form.confirmBill",
    defaultMessage: "Confirm draft bill",
    description: "Submit button",
  },
  confirmExpense: {
    id: "capture.form.confirmExpense",
    defaultMessage: "Confirm draft expense claim",
    description: "Submit button",
  },
  confirmAsset: {
    id: "capture.form.confirmAsset",
    defaultMessage: "Confirm draft fixed asset",
    description: "Submit button",
  },
  dismiss: {
    id: "capture.form.dismiss",
    defaultMessage: "Not a bill",
    description: "Button: take the item out of the capture inbox",
  },
  skip: { id: "capture.form.skip", defaultMessage: "Skip", description: "Button: next item" },
  duplicateBlocked: {
    id: "capture.duplicate.blocked",
    defaultMessage: "Duplicate — not created",
    description: "Heading of the duplicate block",
  },
  openBill: {
    id: "capture.duplicate.open",
    defaultMessage: "Open {bill}",
    description: "Link to the existing bill",
  },
  draftBill: {
    id: "capture.duplicate.draft",
    defaultMessage: "the draft bill",
    description: "Name of a draft bill without number",
  },
  lookAlike: {
    id: "capture.duplicate.similar",
    defaultMessage: "Looks like a bill already entered",
    description: "Heading of the look-alike warning",
  },
  differentBill: {
    id: "capture.duplicate.different",
    defaultMessage: "It's a different bill — confirm",
    description: "Button: acknowledge the look-alike and confirm",
  },
  confirmed: {
    id: "capture.form.confirmed",
    defaultMessage: "Draft created.",
    description: "Status after confirming",
  },
  openCreated: {
    id: "capture.form.openCreated",
    defaultMessage: "Open the draft",
    description: "Link to the created draft",
  },
  readFailed: {
    id: "capture.failed.title",
    defaultMessage: "Read failed — enter manually",
    description: "Heading of a failed reading",
  },
  readAgain: {
    id: "capture.failed.retry",
    defaultMessage: "Read again",
    description: "Button: read the document again",
  },
  reading: {
    id: "capture.reading",
    defaultMessage: "Reading the document…",
    description: "Status while the document is being read",
  },
  refused: {
    id: "capture.form.refused",
    defaultMessage: "The draft couldn't be created: {detail}",
    description: "Error after confirming",
  },
});
