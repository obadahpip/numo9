import { defineMessages } from "@/i18n";

/** Shared fixed-asset labels (I-01): statuses, methods, conventions, money and rates. */
export const assetLabels = defineMessages({
  status: {
    id: "assets.label.status",
    defaultMessage:
      "{status, select, draft {Draft} registered {Registered} disposed {Disposed} all {All} other {Other}}",
    description: "The asset's status (tab and chip text: never colour alone)",
  },
  method: {
    id: "assets.label.method",
    defaultMessage: "{method, select, sl {Straight-line} db {Declining balance} other {Other}}",
    description: "Amortization method of the accounting book or a CCA class",
  },
  convention: {
    id: "assets.label.convention",
    defaultMessage:
      "{convention, select, full_month {Full month} half_month {Half month} other {Other}}",
    description: "When amortization starts in the in-service month",
  },
  rate: {
    id: "assets.label.rate",
    defaultMessage: "{rate} %",
    description: "A percentage rate, e.g. 20 %",
  },
  classShort: {
    id: "assets.label.classShort",
    defaultMessage: "Class {classNo}",
    description: "A CCA class in a list cell, e.g. Class 8",
  },
  fromBill: {
    id: "assets.label.fromBill",
    defaultMessage: "Bill {number}",
    description: "Where the asset came from: a supplier bill",
  },
  fromJournal: {
    id: "assets.label.fromJournal",
    defaultMessage: "Journal {number}",
    description: "Where the asset came from: a journal",
  },
  manual: {
    id: "assets.label.manual",
    defaultMessage: "Entered",
    description: "Where the asset came from: entered by hand or imported",
  },
});
