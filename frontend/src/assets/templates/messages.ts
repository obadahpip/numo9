/** Messages of the depreciation template importer (I-04-T09; French in I-04-T12). */
import { defineMessages } from "@/i18n";

export const tim = defineMessages({
  title: {
    id: "assets.templates.import.title",
    defaultMessage: "Import a depreciation template",
    description: "Heading of the depreciation template importer (Fixed assets, I-04)",
  },
  back: {
    id: "assets.templates.import.back",
    defaultMessage: "Depreciation templates",
    description: "Link back to the template versions screen",
  },
  stepHeading: {
    id: "assets.templates.import.stepHeading",
    defaultMessage: "Step {n} of 3: {name}",
    description: "Heading of the current step of the three-step importer",
  },
  stepUpload: {
    id: "assets.templates.import.stepUpload",
    defaultMessage: "Upload",
    description: "Importer step 1",
  },
  stepMap: {
    id: "assets.templates.import.stepMap",
    defaultMessage: "Map columns",
    description: "Importer step 2",
  },
  stepReview: {
    id: "assets.templates.import.stepReview",
    defaultMessage: "Review",
    description: "Importer step 3",
  },
  help: {
    id: "assets.templates.import.help",
    defaultMessage:
      "One row per asset category with its book method, rate or useful life, convention, residual %, CCA class and half-year rule, plus a worked example (a Worked example sheet in the Excel file, or a second CSV file). Nothing changes until you publish, and publishing never changes existing assets.",
    description: "Plain-language help of the importer's upload step",
  },
  taxYear: {
    id: "assets.templates.import.taxYear",
    defaultMessage: "Tax year",
    description: "Field: the tax year the template version is for",
  },
  level: {
    id: "assets.templates.import.level",
    defaultMessage: "Applies to",
    description: "Field: organisation or practice level",
  },
  levelOrganisation: {
    id: "assets.templates.import.levelOrganisation",
    defaultMessage: "This organisation",
    description: "Level option",
  },
  levelPractice: {
    id: "assets.templates.import.levelPractice",
    defaultMessage: "Every client of {practice}",
    description: "Level option: the practice's template",
  },
  file: {
    id: "assets.templates.import.file",
    defaultMessage: "Template file (CSV or Excel)",
    description: "File input label",
  },
  exampleFile: {
    id: "assets.templates.import.exampleFile",
    defaultMessage: "Worked example (CSV, when the template is a CSV file)",
    description: "Second file input label",
  },
  next: {
    id: "assets.templates.import.next",
    defaultMessage: "Read the file",
    description: "Button: upload and read the file (goes to the mapping step)",
  },
  classesColumns: {
    id: "assets.templates.import.classesColumns",
    defaultMessage: "Classes",
    description: "Heading of the classes sheet's column mapping",
  },
  exampleColumns: {
    id: "assets.templates.import.exampleColumns",
    defaultMessage: "Worked example",
    description: "Heading of the worked example's column mapping",
  },
  columnFor: {
    id: "assets.templates.import.columnFor",
    defaultMessage: "Field for column {header}",
    description: "Accessible name of a mapping select",
  },
  ignore: {
    id: "assets.templates.import.ignore",
    defaultMessage: "Don't import",
    description: "Mapping option: skip the column",
  },
  required: {
    id: "assets.templates.import.required",
    defaultMessage: "{label} (required)",
    description: "A required field in the mapping select",
  },
  review: {
    id: "assets.templates.import.review",
    defaultMessage: "Review",
    description: "Button: validate with this mapping (goes to the review step)",
  },
  backStep: {
    id: "assets.templates.import.backStep",
    defaultMessage: "Back",
    description: "Button: previous step",
  },
  totals: {
    id: "assets.templates.import.totals",
    defaultMessage:
      "{valid, plural, one {# class is valid} other {# classes are valid}} · {errors, plural, one {# error} other {# errors}}",
    description: "Review totals",
  },
  errorsCaption: {
    id: "assets.templates.import.errorsCaption",
    defaultMessage: "Errors by row and column",
    description: "Caption of the errors table",
  },
  sheet: { id: "assets.templates.import.sheet", defaultMessage: "Sheet", description: "Column" },
  row: { id: "assets.templates.import.row", defaultMessage: "Row", description: "Column" },
  column: {
    id: "assets.templates.import.column",
    defaultMessage: "Column",
    description: "Column header: the file's column",
  },
  value: { id: "assets.templates.import.value", defaultMessage: "Value", description: "Column" },
  reason: { id: "assets.templates.import.reason", defaultMessage: "Reason", description: "Column" },
  sheetClasses: {
    id: "assets.templates.import.sheetClasses",
    defaultMessage: "Classes",
    description: "Sheet name in the errors table",
  },
  sheetExample: {
    id: "assets.templates.import.sheetExample",
    defaultMessage: "Worked example",
    description: "Sheet name in the errors table",
  },
  downloadErrors: {
    id: "assets.templates.import.downloadErrors",
    defaultMessage: "Download errors as XLSX",
    description: "Button: the errors as an Excel file",
  },
  rowsCaption: {
    id: "assets.templates.import.rowsCaption",
    defaultMessage: "Classes read from the file",
    description: "Caption of the valid rows table",
  },
  category: {
    id: "assets.templates.import.category",
    defaultMessage: "Category",
    description: "Column",
  },
  method: {
    id: "assets.templates.import.method",
    defaultMessage: "Book method",
    description: "Column",
  },
  cca: { id: "assets.templates.import.cca", defaultMessage: "CCA class", description: "Column" },
  rateLabel: {
    id: "assets.templates.import.rateLabel",
    defaultMessage: "Declining balance {rate} %",
    description: "A declining-balance row",
  },
  lifeLabel: {
    id: "assets.templates.import.lifeLabel",
    defaultMessage: "Straight-line {months} months",
    description: "A straight-line row",
  },
  selfTestPassed: {
    id: "assets.templates.import.selfTestPassed",
    defaultMessage: "Worked example reproduced to the cent",
    description: "Green self-test result",
  },
  passedMark: {
    id: "assets.templates.import.passedMark",
    defaultMessage: "✓ {text}",
    description: "A passed check, with its text",
  },
  nbvPair: {
    id: "assets.templates.import.nbvPair",
    defaultMessage: "{expected} / {computed}",
    description: "Expected and computed closing net book value",
  },
  selfTestFailed: {
    id: "assets.templates.import.selfTestFailed",
    defaultMessage: "The worked example doesn't match: publishing is blocked",
    description: "Red self-test result (heading of the diff table)",
  },
  selfTestMissing: {
    id: "assets.templates.import.selfTestMissing",
    defaultMessage: "No worked example: add one to publish",
    description: "Self-test result when the file has no worked example",
  },
  diffCaption: {
    id: "assets.templates.import.diffCaption",
    defaultMessage: "Worked example: expected and computed amortization by fiscal year",
    description: "Caption of the self-test diff table",
  },
  year: { id: "assets.templates.import.year", defaultMessage: "Year", description: "Column" },
  expected: {
    id: "assets.templates.import.expected",
    defaultMessage: "Expected",
    description: "Column: the client's figure",
  },
  computed: {
    id: "assets.templates.import.computed",
    defaultMessage: "Computed",
    description: "Column: Numo9's figure",
  },
  difference: {
    id: "assets.templates.import.difference",
    defaultMessage: "Difference",
    description: "Column",
  },
  nbv: {
    id: "assets.templates.import.nbv",
    defaultMessage: "Closing NBV",
    description: "Column: closing net book value",
  },
  matches: {
    id: "assets.templates.import.matches",
    defaultMessage: "Matches",
    description: "A self-test year that matches",
  },
  differs: {
    id: "assets.templates.import.differs",
    defaultMessage: "Differs",
    description: "A self-test year that doesn't match",
  },
  save: {
    id: "assets.templates.import.save",
    defaultMessage: "Save as draft version",
    description: "Button: save the valid file as a draft",
  },
  saved: {
    id: "assets.templates.import.saved",
    defaultMessage: "Saved as draft version {number} for {year}.",
    description: "Status after saving",
  },
  publish: {
    id: "assets.templates.import.publish",
    defaultMessage: "Publish for {year}",
    description: "Button: publish the draft",
  },
  published: {
    id: "assets.templates.import.published",
    defaultMessage:
      "Published. New assets of these categories now start from this template; existing assets are unchanged.",
    description: "Status after publishing",
  },
  failed: {
    id: "assets.templates.import.failed",
    defaultMessage: "The file couldn't be read: {reason}",
    description: "Error line",
  },
  fixFirst: {
    id: "assets.templates.import.fixFirst",
    defaultMessage: "Correct the errors in the file, then upload it again.",
    description: "Hint when the review shows errors",
  },
});
