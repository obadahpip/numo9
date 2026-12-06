import { defineMessages } from "@/i18n";

/** Pay stubs of a run and the stub viewer (N-05-T09, frames n05-501 / n05-500). */
export const sm = defineMessages({
  title: {
    id: "payroll.stubs.title",
    defaultMessage: "Pay stubs · Pay run {number}",
    description: "Heading of a run's pay stubs screen",
  },
  loading: {
    id: "payroll.stubs.loading",
    defaultMessage: "Loading pay stubs…",
    description: "Shown while the stubs load",
  },
  unavailable: {
    id: "payroll.stubs.unavailable",
    defaultMessage: "Pay stubs can't be shown right now. Try again in a moment.",
    description: "Error when the stubs can't be loaded",
  },
  backToRun: {
    id: "payroll.stubs.backToRun",
    defaultMessage: "Back to pay run {number}",
    description: "Link back to the pay run",
  },
  notPosted: {
    id: "payroll.stubs.notPosted",
    defaultMessage: "Pay stubs are made once the run is posted.",
    description: "Shown for a run that isn't posted yet",
  },
  none: {
    id: "payroll.stubs.none",
    defaultMessage: "No pay stubs yet. They are made in the background right after posting.",
    description: "Empty state of a posted run without stubs",
  },
  generate: {
    id: "payroll.stubs.generate",
    defaultMessage: "Make pay stubs",
    description: "Button: start making the run's stubs",
  },
  retry: {
    id: "payroll.stubs.retry",
    defaultMessage: "Make failed stubs again",
    description: "Button: retry the stubs that failed",
  },
  batch: {
    id: "payroll.stubs.batch",
    defaultMessage: "{status}: {ready} of {total} ready",
    description: "Generation status: status label, stubs ready, total",
  },
  batchFailed: {
    id: "payroll.stubs.batchFailed",
    defaultMessage: "{failed} failed",
    description: "How many stubs failed to generate",
  },
  refresh: {
    id: "payroll.stubs.refresh",
    defaultMessage: "Refresh",
    description: "Button: reload the stubs",
  },
  search: {
    id: "payroll.stubs.search",
    defaultMessage: "Search employee",
    description: "Label of the employee search box",
  },
  colEmployee: {
    id: "payroll.stubs.colEmployee",
    defaultMessage: "Employee",
    description: "Column heading",
  },
  colNet: { id: "payroll.stubs.colNet", defaultMessage: "Net pay", description: "Column heading" },
  colVersion: {
    id: "payroll.stubs.colVersion",
    defaultMessage: "Version",
    description: "Column heading",
  },
  colLanguage: {
    id: "payroll.stubs.colLanguage",
    defaultMessage: "Language",
    description: "Column heading",
  },
  colStatus: {
    id: "payroll.stubs.colStatus",
    defaultMessage: "Status",
    description: "Column heading",
  },
  version: {
    id: "payroll.stubs.version",
    defaultMessage: "v{version}",
    description: "Stub version chip, e.g. v2",
  },
  reissued: {
    id: "payroll.stubs.reissued",
    defaultMessage: "v{version} · re-issued",
    description: "Version chip of a re-issued stub",
  },
  open: {
    id: "payroll.stubs.open",
    defaultMessage: "Open {name}'s stub",
    description: "Accessible label of the button opening a stub",
  },
  // ---- viewer -------------------------------------------------------------------------------
  viewerTitle: {
    id: "payroll.stubs.viewerTitle",
    defaultMessage: "{name} — stub {number}",
    description: "Heading of the stub viewer",
  },
  takeHome: {
    id: "payroll.stubs.takeHome",
    defaultMessage: "Take-home pay",
    description: "Label of the net pay amount (plain language)",
  },
  netPayDeposit: {
    id: "payroll.stubs.netPayDeposit",
    defaultMessage: "Net pay · deposited to {account}",
    description: "Under the take-home pay: direct deposit to the masked account",
  },
  netPayCheque: {
    id: "payroll.stubs.netPayCheque",
    defaultMessage: "Net pay · paid by cheque",
    description: "Under the take-home pay: paid by cheque",
  },
  period: {
    id: "payroll.stubs.period",
    defaultMessage: "{period} · paid {payDate}",
    description: "Pay period and pay date",
  },
  ytd: {
    id: "payroll.stubs.ytd",
    defaultMessage: "YTD {amount}",
    description: "Year-to-date amount",
  },
  colItem: { id: "payroll.stubs.colItem", defaultMessage: "Item", description: "Column heading" },
  colCurrent: {
    id: "payroll.stubs.colCurrent",
    defaultMessage: "This pay",
    description: "Column heading: amount of this pay",
  },
  colYtd: {
    id: "payroll.stubs.colYtd",
    defaultMessage: "Year to date",
    description: "Column heading",
  },
  vacation: {
    id: "payroll.stubs.vacation",
    defaultMessage: "Vacation balance",
    description: "Heading of the vacation balance card",
  },
  vacationBalance: {
    id: "payroll.stubs.vacationBalance",
    defaultMessage: "{days} days · {hours} h",
    description: "Vacation balance in days and hours",
  },
  vacationBanked: {
    id: "payroll.stubs.vacationBanked",
    defaultMessage: "{amount} banked",
    description: "Vacation pay banked in dollars",
  },
  download: {
    id: "payroll.stubs.download",
    defaultMessage: "Download PDF",
    description: "Button: download the stub PDF",
  },
  downloadFailed: {
    id: "payroll.stubs.downloadFailed",
    defaultMessage: "The PDF can't be downloaded right now. Try again in a moment.",
    description: "Error when the signed PDF link can't be made",
  },
  openLine: {
    id: "payroll.stubs.openLine",
    defaultMessage: "Open run line",
    description: "Link to the employee's line in the pay run",
  },
  openJournal: {
    id: "payroll.stubs.openJournal",
    defaultMessage: "Open journal {number}",
    description: "Link to the payroll journal",
  },
  versions: {
    id: "payroll.stubs.versions",
    defaultMessage: "Versions",
    description: "Heading of the stub's version history",
  },
  versionLine: {
    id: "payroll.stubs.versionLine",
    defaultMessage: "{date} · {name}",
    description: "When and by whom a version was made",
  },
  system: {
    id: "payroll.stubs.system",
    defaultMessage: "System (after posting)",
    description: "A version made by the generation job",
  },
  original: {
    id: "payroll.stubs.original",
    defaultMessage: "Original",
    description: "Reason shown for the first version",
  },
  current: {
    id: "payroll.stubs.current",
    defaultMessage: "Current",
    description: "Marks the current version",
  },
  kept: {
    id: "payroll.stubs.kept",
    defaultMessage: "Kept",
    description: "Marks an older version that is kept",
  },
  // ---- re-issue (N-05-T10) -------------------------------------------------------------------
  reissue: {
    id: "payroll.stubs.reissue",
    defaultMessage: "Re-issue…",
    description: "Button: re-issue the stub after a correction",
  },
  reissueTitle: {
    id: "payroll.stubs.reissueTitle",
    defaultMessage: "Re-issue {name}'s stub as version {version}",
    description: "Title of the re-issue dialog",
  },
  reissueHelp: {
    id: "payroll.stubs.reissueHelp",
    defaultMessage:
      "A new version is made from the pay run's figures as they stand now and stamped “Re-issued — replaces version {version}”. Version {version} is kept and stays downloadable.",
    description: "What a re-issue does",
  },
  reissueReason: {
    id: "payroll.stubs.reissueReason",
    defaultMessage: "Why is the stub re-issued?",
    description: "Label of the reason field",
  },
  reissueHint: {
    id: "payroll.stubs.reissueHint",
    defaultMessage: "At least {min} characters. The employee sees the reason on the new stub.",
    description: "Hint under the reason field",
  },
  reissueConfirm: {
    id: "payroll.stubs.reissueConfirm",
    defaultMessage: "Make version {version}",
    description: "Button: confirm the re-issue",
  },
  reissueStarted: {
    id: "payroll.stubs.reissueStarted",
    defaultMessage: "Version {version} is being made. It becomes the current stub when it's ready.",
    description: "Shown after a re-issue was started",
  },
  reissueFailed: {
    id: "payroll.stubs.reissueFailed",
    defaultMessage: "The stub couldn't be re-issued. Try again in a moment.",
    description: "Error without a server reason",
  },
  cancel: { id: "payroll.stubs.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "payroll.stubs.close", defaultMessage: "Close", description: "Dialog close label" },
  pickOne: {
    id: "payroll.stubs.pickOne",
    defaultMessage: "Choose an employee to see the stub.",
    description: "Viewer placeholder",
  },
});

/** Payroll register screen (N-05-T09, frame n05-502). */
export const gm = defineMessages({
  title: {
    id: "payroll.register.title",
    defaultMessage: "Payroll register",
    description: "Heading of the payroll register",
  },
  loading: {
    id: "payroll.register.loading",
    defaultMessage: "Loading the register…",
    description: "Shown while the register loads",
  },
  unavailable: {
    id: "payroll.register.unavailable",
    defaultMessage: "The register can't be shown: {reason}",
    description: "Error with the server's reason",
  },
  runLabel: {
    id: "payroll.register.runLabel",
    defaultMessage: "Pay run",
    description: "Field: pay run number",
  },
  fromLabel: {
    id: "payroll.register.fromLabel",
    defaultMessage: "Pay dates from",
    description: "Field: first pay date",
  },
  toLabel: {
    id: "payroll.register.toLabel",
    defaultMessage: "to",
    description: "Field: last pay date",
  },
  departmentLabel: {
    id: "payroll.register.departmentLabel",
    defaultMessage: "Department code",
    description: "Field: department filter",
  },
  groupLabel: {
    id: "payroll.register.groupLabel",
    defaultMessage: "Group by department",
    description: "Checkbox: group the rows by department",
  },
  show: {
    id: "payroll.register.show",
    defaultMessage: "Show",
    description: "Button: run the register",
  },
  needParams: {
    id: "payroll.register.needParams",
    defaultMessage: "Enter a pay run number or a range of pay dates.",
    description: "Prompt before anything is chosen",
  },
  ties: {
    id: "payroll.register.ties",
    defaultMessage: "Ties to journal {journal}",
    description: "Chip: the register equals the payroll journal",
  },
  doesNotTie: {
    id: "payroll.register.doesNotTie",
    defaultMessage: "Fix before continuing: {run} doesn't tie to journal {journal}",
    description: "Chip: the register differs from the journal",
  },
  notChecked: {
    id: "payroll.register.notChecked",
    defaultMessage: "{run}: not checked yet",
    description: "Chip: no tie-out yet",
  },
  tieTitle: {
    id: "payroll.register.tieTitle",
    defaultMessage: "Tie-out — register vs payroll journal, per GL account",
    description: "Heading of the tie-out table",
  },
  colAccount: {
    id: "payroll.register.colAccount",
    defaultMessage: "Account",
    description: "Column heading",
  },
  colRegister: {
    id: "payroll.register.colRegister",
    defaultMessage: "Register",
    description: "Column heading",
  },
  colJournal: {
    id: "payroll.register.colJournal",
    defaultMessage: "Journal",
    description: "Column heading",
  },
  colDifference: {
    id: "payroll.register.colDifference",
    defaultMessage: "Difference",
    description: "Column heading",
  },
  colEmployee: {
    id: "payroll.register.colEmployee",
    defaultMessage: "Employee",
    description: "Column heading",
  },
  export: {
    id: "payroll.register.export",
    defaultMessage: "Export {format}",
    description: "Link: export the register as PDF / XLSX / CSV",
  },
  drill: {
    id: "payroll.register.drill",
    defaultMessage: "Show {name}'s lines",
    description: "Accessible label of a register row button",
  },
  drillTitle: {
    id: "payroll.register.drillTitle",
    defaultMessage: "Drill-down · {name}",
    description: "Heading of the drill-down panel",
  },
  drillLine: {
    id: "payroll.register.drillLine",
    defaultMessage: "Pay run {number} · {payDate}",
    description: "One pay run line of the employee",
  },
  openLine: {
    id: "payroll.register.openLine",
    defaultMessage: "Open run line",
    description: "Link to the run line",
  },
  openJournal: {
    id: "payroll.register.openJournal",
    defaultMessage: "Open journal {number}",
    description: "Link to the payroll journal",
  },
  openStubs: {
    id: "payroll.register.openStubs",
    defaultMessage: "View stub",
    description: "Link to the run's pay stubs",
  },
  close: {
    id: "payroll.register.close",
    defaultMessage: "Close",
    description: "Button: close the drill-down",
  },
});
