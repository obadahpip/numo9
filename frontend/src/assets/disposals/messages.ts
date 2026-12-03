/** Messages of the disposal drawer and disposal list (I-05-T10). */
import { defineMessages } from "@/i18n";

export const dm = defineMessages({
  dispose: {
    id: "disposal.dispose",
    defaultMessage: "Dispose…",
    description: "Button on a registered asset that opens the disposal drawer (I-05)",
  },
  title: {
    id: "disposal.title",
    defaultMessage: "Dispose of {number} · {name}",
    description: "Title of the disposal drawer: asset number and name",
  },
  close: {
    id: "disposal.close",
    defaultMessage: "Close",
    description: "Accessible name of the drawer's close button",
  },
  intro: {
    id: "disposal.intro",
    defaultMessage:
      "The asset is amortized to the disposal date first; the preview shows both books before anything is posted.",
    description: "One sentence under the disposal drawer's title",
  },
  date: {
    id: "disposal.date",
    defaultMessage: "Disposal date",
    description: "Label of the disposal date field",
  },
  kind: {
    id: "disposal.kind",
    defaultMessage: "Type",
    description: "Label of the disposal type choice (sale, scrap, trade-in, lost)",
  },
  kindName: {
    id: "disposal.kindName",
    defaultMessage:
      "{kind, select, sale {Sale} scrap {Scrap} trade_in {Trade-in} lost {Lost or stolen} other {Other}}",
    description: "Name of a disposal type",
  },
  proceeds: {
    id: "disposal.proceeds",
    defaultMessage: "Proceeds (CAD)",
    description: "Label of the proceeds field (Canadian dollars)",
  },
  proceedsHint: {
    id: "disposal.proceedsHint",
    defaultMessage: "0.00 for a scrap or a loss; left empty with a linked document, its amount.",
    description: "Hint under the proceeds field",
  },
  costPct: {
    id: "disposal.costPct",
    defaultMessage: "Part disposed (%)",
    description: "Label of the percentage of the asset disposed of",
  },
  costPctHint: {
    id: "disposal.costPctHint",
    defaultMessage: "100 for the whole asset; less for a part of the cost still carried.",
    description: "Hint under the part-disposed field",
  },
  link: {
    id: "disposal.link",
    defaultMessage: "Proceeds received by",
    description: "Label of the choice of the invoice or receive money the proceeds came in by",
  },
  notYet: {
    id: "disposal.notYet",
    defaultMessage: "Not linked (proceeds wait in the clearing account)",
    description: "Option: no document linked to the disposal yet",
  },
  linkOption: {
    id: "disposal.linkOption",
    defaultMessage: "{label} · {amount}",
    description: "Option of an invoice / receive money with proceeds in the clearing account",
  },
  notes: {
    id: "disposal.notes",
    defaultMessage: "Notes",
    description: "Label of the optional notes field",
  },
  previewing: {
    id: "disposal.previewing",
    defaultMessage: "Working out both books…",
    description: "Shown while the preview is being calculated",
  },
  summary: {
    id: "disposal.summary",
    defaultMessage:
      "Accounting: {result, select, gain {gain {amount}} loss {loss {amount}} other {no gain or loss}} · Tax: reduces Class {classNo} UCC by {disposition}",
    description: "The one-sentence summary of a disposal in both books (amounts without currency)",
  },
  capitalGainNote: {
    id: "disposal.capitalGainNote",
    defaultMessage: "Capital gain of {amount}: proceeds above the capital cost.",
    description: "Note when the proceeds exceed the capital cost (capital gain flag)",
  },
  accountingBook: {
    id: "disposal.accountingBook",
    defaultMessage: "Accounting book",
    description: "Heading of the accounting-book column of the preview",
  },
  taxBook: {
    id: "disposal.taxBook",
    defaultMessage: "Tax book (CCA)",
    description: "Heading of the tax-book column of the preview",
  },
  catchUp: {
    id: "disposal.catchUp",
    defaultMessage:
      "Catch-up amortization{months, plural, =0 {} one { (# month)} other { (# months)}}",
    description: "Row: amortization charged to the disposal date first",
  },
  catchUpPeriod: {
    id: "disposal.catchUpPeriod",
    defaultMessage: "{label} ({from} – {to})",
    description: "Catch-up row label with the first and last day charged",
  },
  kindWithLink: {
    id: "disposal.kindWithLink",
    defaultMessage: "{kind} · {link}",
    description: "Disposal type and the document the proceeds came in by",
  },
  percent: {
    id: "disposal.percent",
    defaultMessage: "{value} %",
    description: "The part disposed, in percent",
  },
  costRemoved: {
    id: "disposal.costRemoved",
    defaultMessage: "Cost removed",
    description: "Row: the cost taken out of the books",
  },
  accumRemoved: {
    id: "disposal.accumRemoved",
    defaultMessage: "Accumulated amortization removed",
    description: "Row: accumulated amortization taken out",
  },
  nbv: {
    id: "disposal.nbv",
    defaultMessage: "Net book value",
    description: "Row: net book value of the part disposed",
  },
  proceedsRow: {
    id: "disposal.proceedsRow",
    defaultMessage: "Proceeds",
    description: "Row: proceeds",
  },
  gainLoss: {
    id: "disposal.gainLoss",
    defaultMessage:
      "{result, select, gain {Gain on disposal} loss {Loss on disposal} other {Gain or loss}}",
    description: "Row: book gain or loss",
  },
  classYear: {
    id: "disposal.classYear",
    defaultMessage: "Class {classNo} · tax year {year}",
    description: "Row value: CCA class and tax year of the disposition",
  },
  classRow: {
    id: "disposal.classRow",
    defaultMessage: "CCA class",
    description: "Row label: CCA class and tax year",
  },
  capitalCost: {
    id: "disposal.capitalCost",
    defaultMessage: "Capital cost",
    description: "Row: capital cost of the part disposed",
  },
  disposition: {
    id: "disposal.disposition",
    defaultMessage: "Disposition (lesser of proceeds and capital cost)",
    description: "Row: the amount that leaves the CCA class",
  },
  capitalGain: {
    id: "disposal.capitalGain",
    defaultMessage: "Capital gain",
    description: "Row: proceeds above capital cost",
  },
  none: {
    id: "disposal.none",
    defaultMessage: "None",
    description: "No capital gain",
  },
  uccBefore: {
    id: "disposal.uccBefore",
    defaultMessage: "Class {classNo} UCC before",
    description: "Row: the class's UCC before the disposition",
  },
  uccAfter: {
    id: "disposal.uccAfter",
    defaultMessage: "Class {classNo} UCC after",
    description: "Row: the class's UCC after the disposition",
  },
  yearEndNote: {
    id: "disposal.yearEndNote",
    defaultMessage:
      "Recapture or terminal loss is worked out at the tax year end on the CCA schedule.",
    description: "Note in the tax-book column",
  },
  journal: {
    id: "disposal.journal",
    defaultMessage: "Journal",
    description: "Heading of the journal lines of the preview",
  },
  account: { id: "disposal.account", defaultMessage: "Account", description: "Column" },
  debit: { id: "disposal.debit", defaultMessage: "Debit", description: "Column" },
  credit: { id: "disposal.credit", defaultMessage: "Credit", description: "Column" },
  book: { id: "disposal.book", defaultMessage: "Book", description: "Column" },
  bookName: {
    id: "disposal.bookName",
    defaultMessage:
      "{book, select, both {Both books} accounting {Accounting book} tax {Tax book} other {Book}}",
    description: "Which book a journal line belongs to",
  },
  cancel: {
    id: "disposal.cancel",
    defaultMessage: "Cancel",
    description: "Closes the drawer without posting",
  },
  post: {
    id: "disposal.post",
    defaultMessage: "Post disposal",
    description: "Posts the disposal",
  },
  posting: {
    id: "disposal.posting",
    defaultMessage: "Posting…",
    description: "While the disposal is being posted",
  },
  posted: {
    id: "disposal.posted",
    defaultMessage: "Disposal posted: journal {journal}.",
    description: "Success message after posting a disposal",
  },
  history: {
    id: "disposal.history",
    defaultMessage: "Disposals",
    description: "Heading of the list of disposals (asset page, Disposed tab)",
  },
  report: {
    id: "disposal.report",
    defaultMessage: "Disposal schedule (accounting and tax books)",
    description: "Link from the disposal list to the asset disposals report (I-05-T11)",
  },
  empty: {
    id: "disposal.empty",
    defaultMessage: "No disposal yet.",
    description: "Empty list of disposals",
  },
  colAsset: { id: "disposal.colAsset", defaultMessage: "Asset", description: "Column" },
  colDate: { id: "disposal.colDate", defaultMessage: "Disposed", description: "Column" },
  colKind: { id: "disposal.colKind", defaultMessage: "Type", description: "Column" },
  colPart: { id: "disposal.colPart", defaultMessage: "Part", description: "Column" },
  colGain: { id: "disposal.colGain", defaultMessage: "Gain / (loss)", description: "Column" },
  colDisposition: {
    id: "disposal.colDisposition",
    defaultMessage: "Disposition (tax)",
    description: "Column",
  },
  colStatus: { id: "disposal.colStatus", defaultMessage: "Status", description: "Column" },
  colActions: { id: "disposal.colActions", defaultMessage: "Actions", description: "Column" },
  undo: {
    id: "disposal.undo",
    defaultMessage: "Undo disposal",
    description: "Link that reverses a disposal while its period is open",
  },
  undoTitle: {
    id: "disposal.undoTitle",
    defaultMessage: "Undo the disposal of {number}",
    description: "Title of the undo dialog",
  },
  undoIntro: {
    id: "disposal.undoIntro",
    defaultMessage:
      "The journal is reversed (never deleted), the asset and the CCA class are restored.",
    description: "Sentence in the undo dialog",
  },
  reason: {
    id: "disposal.reason",
    defaultMessage: "Reason (10 characters at least)",
    description: "Label of the reason field of the undo dialog",
  },
  undoConfirm: {
    id: "disposal.undoConfirm",
    defaultMessage: "Undo disposal",
    description: "Confirm button of the undo dialog",
  },
  undone: {
    id: "disposal.undone",
    defaultMessage: "Disposal reversed.",
    description: "Success message after undoing a disposal",
  },
  retry: { id: "disposal.retry", defaultMessage: "Try again", description: "Retry button" },
  loadError: {
    id: "disposal.loadError",
    defaultMessage: "The disposals couldn't be loaded.",
    description: "Error state of the disposal list",
  },
});
