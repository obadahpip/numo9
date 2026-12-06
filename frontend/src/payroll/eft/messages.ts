import { defineMessages } from "@/i18n";

/** Direct-deposit file panel of wizard step 5 and the CPA 005 decoder page (N-06-T10). */
export const em = defineMessages({
  title: {
    id: "payroll.eft.title",
    defaultMessage: "Download direct-deposit file",
    description: "Heading of the direct-deposit (CPA 005) panel in step 5",
  },
  intro: {
    id: "payroll.eft.intro",
    defaultMessage:
      "The file pays the take-home pay of everyone paid by direct deposit. Upload it in your bank's business banking before its cut-off time.",
    description: "What the direct-deposit file is",
  },
  loading: {
    id: "payroll.eft.loading",
    defaultMessage: "Loading the direct-deposit file…",
    description: "While the panel loads",
  },
  unavailable: {
    id: "payroll.eft.unavailable",
    defaultMessage: "The direct-deposit file can't be shown right now. Try again in a moment.",
    description: "The panel failed to load",
  },
  bank: {
    id: "payroll.eft.bank",
    defaultMessage: "Bank (EFT originator)",
    description: "Label of the bank selector",
  },
  bankOption: {
    id: "payroll.eft.bankOption",
    defaultMessage: "{name} · originator {originator}",
    description: "An option of the bank selector; the originator ID is masked",
  },
  noBank: {
    id: "payroll.eft.noBank",
    defaultMessage:
      "No payroll EFT originator is set up. Add the originator ID, data centre and return account your bank gave you, then come back.",
    description: "No originator to choose",
  },
  summaryCount: {
    id: "payroll.eft.summaryCount",
    defaultMessage: "{count, plural, one {# deposit} other {# deposits}}",
    description: "Number of deposits in the file",
  },
  summaryTotal: {
    id: "payroll.eft.summaryTotal",
    defaultMessage: "Total {total}",
    description: "Total of the file",
  },
  summaryDue: {
    id: "payroll.eft.summaryDue",
    defaultMessage: "Paid on {date}",
    description: "Due date of the deposits (the pay date)",
  },
  summaryLabel: {
    id: "payroll.eft.summaryLabel",
    defaultMessage: "File summary",
    description: "Accessible name of the summary list",
  },
  excludedTitle: {
    id: "payroll.eft.excludedTitle",
    defaultMessage: "Not in the file",
    description: "Heading of the employees left out (cheque, no net pay)",
  },
  blockingTitle: {
    id: "payroll.eft.blockingTitle",
    defaultMessage: "Fix before creating the file",
    description: "Heading of the employees whose bank details block the file",
  },
  person: {
    id: "payroll.eft.person",
    defaultMessage: "{name} — {reason} ({net})",
    description: "An employee left out or blocking, with the reason and net pay",
  },
  create: {
    id: "payroll.eft.create",
    defaultMessage: "Create direct-deposit file",
    description: "Button that creates the file",
  },
  creating: {
    id: "payroll.eft.creating",
    defaultMessage: "Creating…",
    description: "While the file is created",
  },
  noPermission: {
    id: "payroll.eft.noPermission",
    defaultMessage: "You don't have permission to create direct-deposit files.",
    description: "Shown when the person can't create the file",
  },
  notPosted: {
    id: "payroll.eft.notPosted",
    defaultMessage: "Post the run first: the file pays a posted run's take-home pay.",
    description: "Before posting",
  },
  ready: {
    id: "payroll.eft.ready",
    defaultMessage:
      "File {number} ({name}) created on {date} by {by}: {count, plural, one {# deposit} other {# deposits}}, {total}.",
    description: "The current file",
  },
  checksum: {
    id: "payroll.eft.checksum",
    defaultMessage: "SHA-256 checksum: {sha}",
    description: "Checksum to compare with the bank's",
  },
  download: {
    id: "payroll.eft.download",
    defaultMessage: "Download {name}",
    description: "Download link of the file",
  },
  downloads: {
    id: "payroll.eft.downloads",
    defaultMessage:
      "{count, plural, =0 {Not downloaded yet} one {Downloaded once} other {Downloaded # times}}",
    description: "How many times the file was downloaded",
  },
  sameFile: {
    id: "payroll.eft.sameFile",
    defaultMessage: "This run already had a file: it's the same one.",
    description: "A repeated create answered the existing file",
  },
  recreate: {
    id: "payroll.eft.recreate",
    defaultMessage: "Create again…",
    description: "Opens the re-create form (bank rejected the file)",
  },
  reason: {
    id: "payroll.eft.reason",
    defaultMessage: "Why create it again? (for example, the bank rejected it)",
    description: "Label of the reason field",
  },
  recreateConfirm: {
    id: "payroll.eft.recreateConfirm",
    defaultMessage: "Create new file",
    description: "Confirms the re-creation",
  },
  recreateNote: {
    id: "payroll.eft.recreateNote",
    defaultMessage:
      "The new file takes file creation number {number}; the old one is kept as replaced.",
    description: "What re-creating does",
  },
  decoderTitle: {
    id: "payroll.eft.decoderTitle",
    defaultMessage: "EFT file decoder (CPA 005)",
    description: "Heading of the developer decoder page",
  },
  decoderIntro: {
    id: "payroll.eft.decoderIntro",
    defaultMessage:
      "For support and testing bank variants: choose or paste a CPA 005 file to see every record field by field. Nothing is saved.",
    description: "What the decoder page does",
  },
  decoderFile: {
    id: "payroll.eft.decoderFile",
    defaultMessage: "CPA 005 file",
    description: "Label of the file input",
  },
  decoderPaste: {
    id: "payroll.eft.decoderPaste",
    defaultMessage: "Or paste its contents",
    description: "Label of the text area",
  },
  decode: {
    id: "payroll.eft.decode",
    defaultMessage: "Decode",
    description: "Decodes the file",
  },
  decoderValid: {
    id: "payroll.eft.decoderValid",
    defaultMessage:
      "Valid file: {records} records, {count, plural, one {# credit} other {# credits}}, {total}.",
    description: "Result of a valid file",
  },
  decoderInvalid: {
    id: "payroll.eft.decoderInvalid",
    defaultMessage: "{count, plural, one {# problem} other {# problems}} found.",
    description: "Result of an invalid file",
  },
  problem: {
    id: "payroll.eft.problem",
    defaultMessage: "Record {record}, {field}: {message}",
    description: "One validation problem",
  },
  recordHeading: {
    id: "payroll.eft.recordHeading",
    defaultMessage: "Record {record} · {type}",
    description: "Heading of a decoded record",
  },
  segmentHeading: {
    id: "payroll.eft.segmentHeading",
    defaultMessage: "Segment {segment} · {amount} · {date}",
    description: "Heading of a decoded payment segment",
  },
  colField: { id: "payroll.eft.colField", defaultMessage: "Field", description: "Column" },
  colPositions: {
    id: "payroll.eft.colPositions",
    defaultMessage: "Positions",
    description: "Column",
  },
  colValue: { id: "payroll.eft.colValue", defaultMessage: "Value", description: "Column" },
});
