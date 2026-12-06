import { defineMessages } from "@/i18n";

/** Pay item types grid and the T4 / RL-1 box and code picker (N-03-T13). */
export const im = defineMessages({
  title: {
    id: "payroll.items.title",
    defaultMessage: "Earnings, deductions & benefits",
    description: "Heading of the pay item types page",
  },
  intro: {
    id: "payroll.items.intro",
    defaultMessage:
      "How each pay item is calculated, taxed and reported on the T4 and RL-1. System types are seeded for you; add your own.",
    description: "Intro under the heading",
  },
  loading: {
    id: "payroll.items.loading",
    defaultMessage: "Loading pay item types…",
    description: "Loading state",
  },
  unavailable: {
    id: "payroll.items.unavailable",
    defaultMessage: "The pay item types can't be shown right now. Try again in a moment.",
    description: "Load error",
  },
  retry: {
    id: "payroll.items.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  categoriesLabel: {
    id: "payroll.items.categoriesLabel",
    defaultMessage: "Categories",
    description: "Accessible name of the category tabs",
  },
  all: {
    id: "payroll.items.all",
    defaultMessage: "All {count}",
    description: "Tab with every type and its count",
  },
  categoryTab: {
    id: "payroll.items.categoryTab",
    defaultMessage:
      "{category, select, earning {Earnings} pre_tax_deduction {Pre-tax deductions} post_tax_deduction {Post-tax deductions} taxable_benefit {Taxable benefits} reimbursement {Reimbursements} other {Employer contributions}} {count}",
    description: "Category tab with its count",
  },
  category: {
    id: "payroll.items.category",
    defaultMessage:
      "{category, select, earning {Earning} pre_tax_deduction {Pre-tax deduction} post_tax_deduction {Post-tax deduction} taxable_benefit {Taxable benefit} reimbursement {Non-taxable reimbursement} other {Employer contribution}}",
    description: "A category name",
  },
  search: {
    id: "payroll.items.search",
    defaultMessage: "Search types",
    description: "Label of the search field",
  },
  newType: {
    id: "payroll.items.newType",
    defaultMessage: "New type",
    description: "Button that opens the editor for a new type",
  },
  colName: {
    id: "payroll.items.colName",
    defaultMessage: "Name",
    description: "Column",
  },
  colCategory: {
    id: "payroll.items.colCategory",
    defaultMessage: "Category",
    description: "Column",
  },
  colTreatment: {
    id: "payroll.items.colTreatment",
    defaultMessage: "Treatment",
    description: "Column",
  },
  colCalculation: {
    id: "payroll.items.colCalculation",
    defaultMessage: "Calculation",
    description: "Column",
  },
  colT4: {
    id: "payroll.items.colT4",
    defaultMessage: "T4",
    description: "Column: T4 box and code",
  },
  colRl1: {
    id: "payroll.items.colRl1",
    defaultMessage: "RL-1",
    description: "Column: RL-1 box",
  },
  colAccount: {
    id: "payroll.items.colAccount",
    defaultMessage: "GL account",
    description: "Column",
  },
  colType: {
    id: "payroll.items.colType",
    defaultMessage: "Type",
    description: "Column: system or custom",
  },
  system: {
    id: "payroll.items.system",
    defaultMessage: "System",
    description: "Badge of a system type",
  },
  custom: {
    id: "payroll.items.custom",
    defaultMessage: "Custom",
    description: "Badge of a type the organisation made",
  },
  inactive: {
    id: "payroll.items.inactive",
    defaultMessage: "Inactive",
    description: "Badge of an inactive type",
  },
  notReported: {
    id: "payroll.items.notReported",
    defaultMessage: "Not taxed · not reported",
    description: "Treatment cell of an item that adds to no base and no slip",
  },
  noAccount: {
    id: "payroll.items.noAccount",
    defaultMessage: "From the GL mapping",
    description: "GL account cell when the type has none of its own",
  },
  none: {
    id: "payroll.items.none",
    defaultMessage: "—",
    description: "Nothing",
  },
  empty: {
    id: "payroll.items.empty",
    defaultMessage: "No types match. Clear the search or choose another category.",
    description: "Empty result",
  },
  flag: {
    id: "payroll.items.flag",
    defaultMessage:
      "{flag, select, taxable_federal {Tax} taxable_provincial {Prov. tax} taxable_quebec {QC tax} pensionable {CPP/QPP} insurable {EI} qpip_insurable {QPIP} vacationable {Vac} non_cash {Non-cash} other {EI with cash pay}}",
    description: "Short chip of a treatment flag",
  },
  flagLong: {
    id: "payroll.items.flagLong",
    defaultMessage:
      "{flag, select, taxable_federal {Taxable — federal} taxable_provincial {Taxable — provincial} taxable_quebec {Taxable — Québec} pensionable {CPP / QPP pensionable} insurable {EI insurable} qpip_insurable {QPIP insurable} vacationable {Vacationable} non_cash {Non-cash (benefit in kind)} other {EI insurable when cash pay is paid}}",
    description: "Checkbox label of a treatment flag",
  },
  reduces: {
    id: "payroll.items.reduces",
    defaultMessage: "Reduces {flag}",
    description: "Chip of a pre-tax deduction: the tax it reduces",
  },
  chipsLegend: {
    id: "payroll.items.chipsLegend",
    defaultMessage:
      "Chips: Tax = federal and provincial income tax · QC = Québec tax · CPP = CPP/QPP pensionable · EI = insurable · QPIP · Vac = earns vacation pay.",
    description: "Legend under the grid",
  },
  calc: {
    id: "payroll.items.calc",
    defaultMessage:
      "{method, select, fixed {Fixed amount} hours {Hours × rate × {multiplier}} percent {Percentage of {base}} other {Formula: {formula}}}",
    description: "Calculation cell",
  },
  editTitle: {
    id: "payroll.items.editTitle",
    defaultMessage: "Edit — {name}",
    description: "Editor heading for an existing type",
  },
  newTitle: {
    id: "payroll.items.newTitle",
    defaultMessage: "New pay item type",
    description: "Editor heading for a new type",
  },
  systemNote: {
    id: "payroll.items.systemNote",
    defaultMessage:
      "A system type keeps its treatment, calculation and slip boxes. You can change its name, GL account, order and whether it is active.",
    description: "Note in the editor of a system type",
  },
  fieldName: {
    id: "payroll.items.fieldName",
    defaultMessage: "Name",
    description: "Editor field",
  },
  fieldCode: {
    id: "payroll.items.fieldCode",
    defaultMessage: "Code",
    description: "Editor field",
  },
  fieldCodeHint: {
    id: "payroll.items.fieldCodeHint",
    defaultMessage: "Lower-case letters, digits and _ ; it never changes.",
    description: "Hint under the code field",
  },
  fieldCategory: {
    id: "payroll.items.fieldCategory",
    defaultMessage: "Category",
    description: "Editor field",
  },
  fieldCalc: {
    id: "payroll.items.fieldCalc",
    defaultMessage: "Calculation",
    description: "Editor field",
  },
  fieldMultiplier: {
    id: "payroll.items.fieldMultiplier",
    defaultMessage: "Multiplier",
    description: "Editor field",
  },
  fieldBase: {
    id: "payroll.items.fieldBase",
    defaultMessage: "Percentage of",
    description: "Editor field",
  },
  fieldActive: {
    id: "payroll.items.fieldActive",
    defaultMessage: "Active (takes new pay items)",
    description: "Editor checkbox",
  },
  treatment: {
    id: "payroll.items.treatment",
    defaultMessage: "Treatment",
    description: "Editor group of flags",
  },
  reporting: {
    id: "payroll.items.reporting",
    defaultMessage: "Slip reporting",
    description: "Editor group of slip boxes",
  },
  t4Box: {
    id: "payroll.items.t4Box",
    defaultMessage: "T4 box",
    description: "Picker button label",
  },
  t4Code: {
    id: "payroll.items.t4Code",
    defaultMessage: "T4 other-information code",
    description: "Picker button label",
  },
  rl1Box: {
    id: "payroll.items.rl1Box",
    defaultMessage: "RL-1 box",
    description: "Picker button label",
  },
  notReportedField: {
    id: "payroll.items.notReportedField",
    defaultMessage: "Not reported on a slip",
    description: "Explicit choice in the editor",
  },
  choose: {
    id: "payroll.items.choose",
    defaultMessage: "Choose…",
    description: "Picker button when nothing is chosen",
  },
  clear: {
    id: "payroll.items.clear",
    defaultMessage: "Clear",
    description: "Clears a chosen box",
  },
  save: {
    id: "payroll.items.save",
    defaultMessage: "Save type",
    description: "Save button",
  },
  saving: {
    id: "payroll.items.saving",
    defaultMessage: "Saving…",
    description: "Save button while saving",
  },
  cancel: {
    id: "payroll.items.cancel",
    defaultMessage: "Cancel",
    description: "Cancel button",
  },
  close: {
    id: "payroll.items.close",
    defaultMessage: "Close",
    description: "Close button of a dialog",
  },
  saved: {
    id: "payroll.items.saved",
    defaultMessage: "{name} saved.",
    description: "Status after saving",
  },
  fixFirst: {
    id: "payroll.items.fixFirst",
    defaultMessage: "Fix before saving",
    description: "Heading of the error list",
  },
  methodFixed: {
    id: "payroll.items.methodFixed",
    defaultMessage: "Fixed amount",
    description: "Calculation option",
  },
  methodHours: {
    id: "payroll.items.methodHours",
    defaultMessage: "Hours × rate × multiplier",
    description: "Calculation option",
  },
  methodPercent: {
    id: "payroll.items.methodPercent",
    defaultMessage: "Percentage of a base",
    description: "Calculation option",
  },
  methodFormula: {
    id: "payroll.items.methodFormula",
    defaultMessage: "Formula",
    description: "Calculation option",
  },
  baseGross: {
    id: "payroll.items.baseGross",
    defaultMessage: "Gross earnings",
    description: "Percentage base option",
  },
  baseRegular: {
    id: "payroll.items.baseRegular",
    defaultMessage: "Regular pay",
    description: "Percentage base option",
  },
  baseVacationable: {
    id: "payroll.items.baseVacationable",
    defaultMessage: "Vacationable earnings",
    description: "Percentage base option",
  },
  pickerTitle: {
    id: "payroll.items.pickerTitle",
    defaultMessage: "Choose where it's reported",
    description: "Heading of the box / code picker",
  },
  pickerSearch: {
    id: "payroll.items.pickerSearch",
    defaultMessage: "Search by box number or words",
    description: "Label of the picker search",
  },
  pickerSlips: {
    id: "payroll.items.pickerSlips",
    defaultMessage: "Slip",
    description: "Accessible name of the slip tabs",
  },
  pickerSlip: {
    id: "payroll.items.pickerSlip",
    defaultMessage: "{slip, select, RL1 {RL-1} other {{slip}}}",
    description: "Slip tab",
  },
  pickerCodes: {
    id: "payroll.items.pickerCodes",
    defaultMessage: "Other-information codes (box 14 includes them)",
    description: "Group heading in the picker",
  },
  pickerBoxes: {
    id: "payroll.items.pickerBoxes",
    defaultMessage: "Boxes",
    description: "Group heading in the picker",
  },
  pickerIncluded: {
    id: "payroll.items.pickerIncluded",
    defaultMessage: "Included in box {box}",
    description: "Note on a code already in a box",
  },
  pickerEmpty: {
    id: "payroll.items.pickerEmpty",
    defaultMessage: "Nothing matches “{query}”.",
    description: "Empty picker result",
  },
  pickerNotReported: {
    id: "payroll.items.pickerNotReported",
    defaultMessage: "Not reported on a slip — only for non-taxable items",
    description: "Explicit no-slip choice in the picker",
  },
  pickerHelp: {
    id: "payroll.items.pickerHelp",
    defaultMessage: "↑ ↓ to move, Enter to choose, Esc to close.",
    description: "Keyboard help in the picker",
  },
});
