import { defineMessages } from "@/i18n";

/** The asset form (I-01-T17): header, Accounting book / Tax book (CCA) columns, preview. */
export const afm = defineMessages({
  newTitle: { id: "assets.form.newTitle", defaultMessage: "New asset", description: "Heading" },
  title: {
    id: "assets.form.title",
    defaultMessage: "{number} · {name}",
    description: "Heading of a saved asset",
  },
  back: {
    id: "assets.form.back",
    defaultMessage: "Fixed assets",
    description: "Link back to the register",
  },
  form: { id: "assets.form.form", defaultMessage: "Asset", description: "Form name" },
  document: {
    id: "assets.form.document",
    defaultMessage: "From the document {name}: it will be attached to the asset.",
    description: "The inbox document the asset is created from (I-01-T12)",
  },
  name: { id: "assets.form.name", defaultMessage: "Name", description: "Field" },
  number: {
    id: "assets.form.number",
    defaultMessage: "Number",
    description: "Field: the asset number (FA-0001)",
  },
  numberHint: {
    id: "assets.form.numberHint",
    defaultMessage: "Leave empty for the next number.",
    description: "Hint under the number",
  },
  type: { id: "assets.form.type", defaultMessage: "Asset type", description: "Field" },
  chooseType: {
    id: "assets.form.chooseType",
    defaultMessage: "Choose a type",
    description: "Empty option of the type",
  },
  accounts: {
    id: "assets.form.accounts",
    defaultMessage: "Cost {cost} · Accumulated {accumulated} · Expense {expense}",
    description: "The type's three accounts under the type field",
  },
  serial: { id: "assets.form.serial", defaultMessage: "Serial number", description: "Field" },
  location: { id: "assets.form.location", defaultMessage: "Location", description: "Field" },
  purchaseDate: {
    id: "assets.form.purchaseDate",
    defaultMessage: "Purchase date",
    description: "Field",
  },
  inServiceDate: {
    id: "assets.form.inServiceDate",
    defaultMessage: "In-service date",
    description: "Field: amortization and CCA start then",
  },
  cost: { id: "assets.form.cost", defaultMessage: "Cost", description: "Field" },
  costHint: {
    id: "assets.form.costHint",
    defaultMessage: "Net of the sales tax you claim back.",
    description: "Hint under the cost",
  },
  source: {
    id: "assets.form.source",
    defaultMessage: "Source",
    description: "Read-only: the bill or journal the asset came from",
  },
  bookTitle: {
    id: "assets.form.bookTitle",
    defaultMessage: "Accounting book",
    description: "Column heading: book amortization",
  },
  taxTitle: {
    id: "assets.form.taxTitle",
    defaultMessage: "Tax book (CCA)",
    description: "Column heading: capital cost allowance",
  },
  method: {
    id: "assets.form.method",
    defaultMessage: "Amortization method",
    description: "Field",
  },
  life: {
    id: "assets.form.life",
    defaultMessage: "Useful life (months)",
    description: "Field (straight-line)",
  },
  lifeHint: {
    id: "assets.form.lifeHint",
    defaultMessage: "= {years, number} years",
    description: "Hint: the useful life in years, e.g. 120 months = 10 years",
  },
  rate: {
    id: "assets.form.rate",
    defaultMessage: "Rate (%)",
    description: "Field (declining balance)",
  },
  residual: {
    id: "assets.form.residual",
    defaultMessage: "Residual value",
    description: "Field",
  },
  convention: {
    id: "assets.form.convention",
    defaultMessage: "Convention",
    description: "Field: full month / half month",
  },
  openingAccum: {
    id: "assets.form.openingAccum",
    defaultMessage: "Opening accumulated amortization",
    description: "Field: for an asset bought before the register's start date",
  },
  openingHint: {
    id: "assets.form.openingHint",
    defaultMessage:
      "Bought before {date}, the register's start: enter the amortization up to then.",
    description: "Hint for an asset bought before the start date",
  },
  ccaClass: { id: "assets.form.ccaClass", defaultMessage: "CCA class", description: "Field" },
  halfYear: {
    id: "assets.form.halfYear",
    defaultMessage: "Half-year rule",
    description: "Checkbox: half the CCA in the year of acquisition",
  },
  aii: {
    id: "assets.form.aii",
    defaultMessage: "Accelerated Investment Incentive",
    description: "Checkbox",
  },
  immediate: {
    id: "assets.form.immediate",
    defaultMessage: "Immediate expensing",
    description: "Checkbox",
  },
  notEligible: {
    id: "assets.form.notEligible",
    defaultMessage: "Not available for this class.",
    description: "Hint beside a disabled CCA option",
  },
  previewTitle: {
    id: "assets.form.previewTitle",
    defaultMessage: "Five-year schedule",
    description: "Heading of the live preview",
  },
  previewCaption: {
    id: "assets.form.previewCaption",
    defaultMessage: "Book amortization and CCA by fiscal year",
    description: "Accessible caption of the preview table",
  },
  colYear: {
    id: "assets.form.colYear",
    defaultMessage: "Year ending",
    description: "Preview column",
  },
  colBook: {
    id: "assets.form.colBook",
    defaultMessage: "Amortization",
    description: "Preview column: book charge",
  },
  colNbv: {
    id: "assets.form.colNbv",
    defaultMessage: "Net book value",
    description: "Preview column",
  },
  colCca: { id: "assets.form.colCca", defaultMessage: "CCA", description: "Preview column" },
  colUcc: {
    id: "assets.form.colUcc",
    defaultMessage: "UCC",
    description: "Preview column: undepreciated capital cost",
  },
  previewTotal: {
    id: "assets.form.previewTotal",
    defaultMessage: "Total",
    description: "Preview total row",
  },
  calculating: {
    id: "assets.form.calculating",
    defaultMessage: "Calculating…",
    description: "Live region while the preview is recalculated",
  },
  cantCalculate: {
    id: "assets.form.cantCalculate",
    defaultMessage: "Can't calculate yet: {fields}.",
    description: "Preview state: fields still missing",
  },
  previewFailed: {
    id: "assets.form.previewFailed",
    defaultMessage: "The preview didn't load.",
    description: "Preview error",
  },
  missingField: {
    id: "assets.form.missingField",
    defaultMessage:
      "{field, select, cost {the cost} in_service_date {the in-service date} useful_life_months {the useful life} book_rate {the rate} book_method {the method} cca_class {the CCA class} other {{field}}}",
    description: "A field the preview still needs",
  },
  emptyCell: { id: "assets.form.emptyCell", defaultMessage: "—", description: "No value" },
  saveDraft: { id: "assets.form.saveDraft", defaultMessage: "Save draft", description: "Button" },
  save: { id: "assets.form.save", defaultMessage: "Save", description: "Button" },
  saveRegister: {
    id: "assets.form.saveRegister",
    defaultMessage: "Save and register",
    description: "Button: save then register (posts nothing)",
  },
  register: {
    id: "assets.form.register",
    defaultMessage: "Register",
    description: "Button: register a draft (posts nothing)",
  },
  registerHint: {
    id: "assets.form.registerHint",
    defaultMessage: "Registering posts nothing: the cost is already in the ledger.",
    description: "Hint beside Register",
  },
  delete: { id: "assets.form.delete", defaultMessage: "Delete draft", description: "Button" },
  saving: { id: "assets.form.saving", defaultMessage: "Saving…", description: "Busy" },
  saved: { id: "assets.form.saved", defaultMessage: "Saved.", description: "Status" },
  registered: {
    id: "assets.form.registered",
    defaultMessage: "Registered.",
    description: "Status after registering",
  },
  fixErrors: {
    id: "assets.form.fixErrors",
    defaultMessage: "Review the fields marked below.",
    description: "Alert when the API refused fields",
  },
  loadFailed: {
    id: "assets.form.loadFailed",
    defaultMessage: "The asset didn't load",
    description: "Error state",
  },
  retry: { id: "assets.form.retry", defaultMessage: "Try again", description: "Button" },
  readOnly: {
    id: "assets.form.readOnly",
    defaultMessage: "This asset is disposed: its record is read-only.",
    description: "Note on a disposed asset",
  },
  registeredNote: {
    id: "assets.form.registeredNote",
    defaultMessage: "Registered on {date}. Changes are kept in the asset's history.",
    description: "Note on a registered asset",
  },
});

/** The CCA class picker (I-01-T18). */
export const ccm = defineMessages({
  placeholder: {
    id: "assets.ccaPicker.placeholder",
    defaultMessage: "Search by number or description, e.g. 8 or furniture",
    description: "Placeholder of the CCA class picker",
  },
  empty: {
    id: "assets.ccaPicker.empty",
    defaultMessage: "No class in force on that date matches.",
    description: "The picker found nothing",
  },
  loading: {
    id: "assets.ccaPicker.loading",
    defaultMessage: "Loading the CCA classes…",
    description: "The picker while the classes load",
  },
  option: {
    id: "assets.ccaPicker.option",
    defaultMessage: "Class {classNo} — {description}",
    description: "A class in the list, e.g. Class 8 — furniture, fixtures, most equipment",
  },
  rateBadge: {
    id: "assets.ccaPicker.rateBadge",
    defaultMessage: "{rate} %",
    description: "The class's rate badge, e.g. 20 %",
  },
  slBadge: {
    id: "assets.ccaPicker.slBadge",
    defaultMessage: "Over the term",
    description: "Badge of a straight-line class (Class 13: over the lease term)",
  },
  costCap: {
    id: "assets.ccaPicker.costCap",
    defaultMessage: "{rateLabel} · cost limit {cap}",
    description: "Second line of a class with a prescribed cost limit (Class 10.1)",
  },
  onDate: {
    id: "assets.ccaPicker.onDate",
    defaultMessage: "Classes in force on {date}.",
    description: "Hint: the classes offered are the ones in force on the in-service date",
  },
  chosen: {
    id: "assets.ccaPicker.chosen",
    defaultMessage: "{label}",
    description: "The chosen class's full label under the picker",
  },
});
