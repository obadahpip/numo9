import { defineMessages } from "@/i18n";

/** Management packs list (K-06-T09). */
export const pm = defineMessages({
  title: {
    id: "reports.packs.title",
    defaultMessage: "Management packs",
    description: "Title of the management packs list",
  },
  intro: {
    id: "reports.packs.intro",
    defaultMessage:
      "One PDF with a cover, contents, the reports you choose, your commentary and the engagement report. Save a pack once, generate it every period.",
    description: "Sentence under the packs title",
  },
  newPack: {
    id: "reports.packs.newPack",
    defaultMessage: "New pack",
    description: "Button creating a pack",
  },
  newName: {
    id: "reports.packs.newName",
    defaultMessage: "Name of the new pack",
    description: "Label of the new pack name field",
  },
  create: {
    id: "reports.packs.create",
    defaultMessage: "Create",
    description: "Creates the pack",
  },
  empty: {
    id: "reports.packs.empty",
    defaultMessage: "No packs yet. Create one to start.",
    description: "Empty packs list",
  },
  lastRun: {
    id: "reports.packs.lastRun",
    defaultMessage: "Last run: {state}",
    description: "The last run of a pack",
  },
  never: {
    id: "reports.packs.never",
    defaultMessage: "Never generated",
    description: "A pack never generated",
  },
  open: {
    id: "reports.packs.open",
    defaultMessage: "Open {name}",
    description: "Link opening a pack",
  },
  failed: {
    id: "reports.packs.failed",
    defaultMessage: "The packs couldn't be loaded.",
    description: "Error loading packs",
  },
  retry: {
    id: "reports.packs.retry",
    defaultMessage: "Try again",
    description: "Retry",
  },
  templates: {
    id: "reports.packs.templates",
    defaultMessage: "Engagement templates",
    description: "Link to the engagement templates",
  },
  actionFailed: {
    id: "reports.packs.actionFailed",
    defaultMessage: "That didn't work: {reason}",
    description: "A request failed with the server's reason",
  },
  unknownError: {
    id: "reports.packs.unknownError",
    defaultMessage: "Please try again.",
    description: "Fallback reason",
  },
});

/** Pack builder (K-06-T09, wireframes K-06.1 and K-06.3). */
export const pb = defineMessages({
  palette: {
    id: "reports.packs.builder.palette",
    defaultMessage: "Add a section",
    description: "Heading of the section palette",
  },
  groupReports: {
    id: "reports.packs.builder.groupReports",
    defaultMessage: "Reports",
    description: "Palette group: reports",
  },
  groupOther: {
    id: "reports.packs.builder.groupOther",
    defaultMessage: "Other",
    description: "Palette group: other sections",
  },
  add: {
    id: "reports.packs.builder.add",
    defaultMessage: "Add {label}",
    description: "Adds a section of this type",
  },
  unavailable: {
    id: "reports.packs.builder.unavailable",
    defaultMessage: "Not in your package",
    description: "A section type outside the package",
  },
  registeredBy: {
    id: "reports.packs.builder.registeredBy",
    defaultMessage: "Added by {owner}",
    description: "A section type registered by another module",
  },
  contents: {
    id: "reports.packs.builder.contents",
    defaultMessage: "Pack contents",
    description: "Heading of the ordered sections",
  },
  fixedFirst: {
    id: "reports.packs.builder.fixedFirst",
    defaultMessage: "Cover · Contents · Branding — always first",
    description: "The pack's fixed parts",
  },
  dragHint: {
    id: "reports.packs.builder.dragHint",
    defaultMessage: "Drag a section, or focus it and press Alt+↑ / Alt+↓ to move it.",
    description: "How to reorder",
  },
  moveUp: {
    id: "reports.packs.builder.moveUp",
    defaultMessage: "Move {title} up",
    description: "Moves a section up",
  },
  moveDown: {
    id: "reports.packs.builder.moveDown",
    defaultMessage: "Move {title} down",
    description: "Moves a section down",
  },
  remove: {
    id: "reports.packs.builder.remove",
    defaultMessage: "Remove {title}",
    description: "Removes a section",
  },
  movedTo: {
    id: "reports.packs.builder.movedTo",
    defaultMessage: "{title} moved to position {position} of {count}.",
    description: "Announcement after a move",
  },
  noSections: {
    id: "reports.packs.builder.noSections",
    defaultMessage: "No sections yet: add one from the list.",
    description: "Empty pack contents",
  },
  selected: {
    id: "reports.packs.builder.selected",
    defaultMessage: "Section {position} · {label}",
    description: "Heading of the selected section's options",
  },
  sectionTitle: {
    id: "reports.packs.builder.sectionTitle",
    defaultMessage: "Title in the pack",
    description: "Option: the section's own title",
  },
  optReport: {
    id: "reports.packs.builder.optReport",
    defaultMessage: "Report",
    description: "Option: which report",
  },
  optBudget: {
    id: "reports.packs.builder.optBudget",
    defaultMessage: "Budget (empty = the approved budget)",
    description: "Option: budget name",
  },
  optHeading: {
    id: "reports.packs.builder.optHeading",
    defaultMessage: "Heading",
    description: "Option: commentary heading",
  },
  optText: {
    id: "reports.packs.builder.optText",
    defaultMessage: "Text",
    description: "Option: commentary text",
  },
  optType: {
    id: "reports.packs.builder.optType",
    defaultMessage: "Engagement report",
    description: "Option: engagement report type",
  },
  optSigning: {
    id: "reports.packs.builder.optSigning",
    defaultMessage: "Signing accountant",
    description: "Option: signing accountant",
  },
  optReportDate: {
    id: "reports.packs.builder.optReportDate",
    defaultMessage: "Report date",
    description: "Option: report date",
  },
  optFramework: {
    id: "reports.packs.builder.optFramework",
    defaultMessage: "Financial reporting framework",
    description: "Option: framework",
  },
  typeCompilation: {
    id: "reports.packs.builder.typeCompilation",
    defaultMessage: "Compilation (CSRS 4200)",
    description: "Engagement type",
  },
  typeReview: {
    id: "reports.packs.builder.typeReview",
    defaultMessage: "Review engagement",
    description: "Engagement type",
  },
  typeNtr: {
    id: "reports.packs.builder.typeNtr",
    defaultMessage: "Notice to reader (legacy)",
    description: "Engagement type",
  },
  packOptions: {
    id: "reports.packs.builder.packOptions",
    defaultMessage: "Cover and contents",
    description: "Heading of the pack options",
  },
  cover: {
    id: "reports.packs.builder.cover",
    defaultMessage: "Cover page",
    description: "Option: cover page",
  },
  toc: {
    id: "reports.packs.builder.toc",
    defaultMessage: "Contents page",
    description: "Option: contents page",
  },
  coverTitle: {
    id: "reports.packs.builder.coverTitle",
    defaultMessage: "Cover title",
    description: "Option: cover title",
  },
  coverSubtitle: {
    id: "reports.packs.builder.coverSubtitle",
    defaultMessage: "Cover subtitle",
    description: "Option: cover subtitle",
  },
  branding: {
    id: "reports.packs.builder.branding",
    defaultMessage: "Show the practice on the cover",
    description: "Option: practice branding",
  },
  preview: {
    id: "reports.packs.builder.preview",
    defaultMessage: "Preview",
    description: "Heading of the thumbnails",
  },
  thumb: {
    id: "reports.packs.builder.thumb",
    defaultMessage: "Page {position}: {title}",
    description: "Accessible name of a thumbnail",
  },
  thumbCover: {
    id: "reports.packs.builder.thumbCover",
    defaultMessage: "Cover",
    description: "Thumbnail of the cover",
  },
  thumbContents: {
    id: "reports.packs.builder.thumbContents",
    defaultMessage: "Contents",
    description: "Thumbnail of the contents",
  },
  save: {
    id: "reports.packs.builder.save",
    defaultMessage: "Save pack",
    description: "Saves the pack definition",
  },
  saved: {
    id: "reports.packs.builder.saved",
    defaultMessage: "Pack saved.",
    description: "Status after saving",
  },
  generate: {
    id: "reports.packs.builder.generate",
    defaultMessage: "Generate pack",
    description: "Opens the generate dialog",
  },
  generateTitle: {
    id: "reports.packs.builder.generateTitle",
    defaultMessage: "Generate {name}",
    description: "Title of the generate dialog",
  },
  generateBody: {
    id: "reports.packs.builder.generateBody",
    defaultMessage:
      "The pack is generated in the background (job tray) from one ledger snapshot. It is a draft, marked “Draft — not for distribution”, until you publish it.",
    description: "Body of the generate dialog",
  },
  from: {
    id: "reports.packs.builder.from",
    defaultMessage: "From",
    description: "Period start",
  },
  to: {
    id: "reports.packs.builder.to",
    defaultMessage: "To",
    description: "Period end",
  },
  book: {
    id: "reports.packs.builder.book",
    defaultMessage: "Book",
    description: "Book of the pack",
  },
  bookAccounting: {
    id: "reports.packs.builder.bookAccounting",
    defaultMessage: "Accounting book",
    description: "Book option",
  },
  bookTax: {
    id: "reports.packs.builder.bookTax",
    defaultMessage: "Tax book",
    description: "Book option",
  },
  start: {
    id: "reports.packs.builder.start",
    defaultMessage: "Generate",
    description: "Starts generating",
  },
  cancel: {
    id: "reports.packs.builder.cancel",
    defaultMessage: "Cancel",
    description: "Cancel",
  },
  close: {
    id: "reports.packs.builder.close",
    defaultMessage: "Close",
    description: "Close",
  },
  runs: {
    id: "reports.packs.builder.runs",
    defaultMessage: "Runs",
    description: "Heading of the runs list",
  },
  noRuns: {
    id: "reports.packs.builder.noRuns",
    defaultMessage: "Not generated yet.",
    description: "No runs",
  },
  colGenerated: {
    id: "reports.packs.builder.colGenerated",
    defaultMessage: "Generated",
    description: "Runs column",
  },
  colPeriod: {
    id: "reports.packs.builder.colPeriod",
    defaultMessage: "Period",
    description: "Runs column",
  },
  colBook: {
    id: "reports.packs.builder.colBook",
    defaultMessage: "Book",
    description: "Runs column",
  },
  colSnapshot: {
    id: "reports.packs.builder.colSnapshot",
    defaultMessage: "Ledger snapshot",
    description: "Runs column",
  },
  colStatus: {
    id: "reports.packs.builder.colStatus",
    defaultMessage: "Status",
    description: "Runs column",
  },
  colPages: {
    id: "reports.packs.builder.colPages",
    defaultMessage: "Pages",
    description: "Runs column",
  },
  statusQueued: {
    id: "reports.packs.builder.statusQueued",
    defaultMessage: "Queued",
    description: "Run status",
  },
  statusRunning: {
    id: "reports.packs.builder.statusRunning",
    defaultMessage: "Generating",
    description: "Run status",
  },
  statusDraft: {
    id: "reports.packs.builder.statusDraft",
    defaultMessage: "Draft",
    description: "Run status: generated, not published",
  },
  statusPublished: {
    id: "reports.packs.builder.statusPublished",
    defaultMessage: "Published",
    description: "Run status",
  },
  statusFailed: {
    id: "reports.packs.builder.statusFailed",
    defaultMessage: "Failed: {reason}",
    description: "Run status with the reason",
  },
  download: {
    id: "reports.packs.builder.download",
    defaultMessage: "Download",
    description: "Downloads the PDF",
  },
  publish: {
    id: "reports.packs.builder.publish",
    defaultMessage: "Publish",
    description: "Publishes a run",
  },
  publishTitle: {
    id: "reports.packs.builder.publishTitle",
    defaultMessage: "Publish this pack?",
    description: "Title of the publish dialog",
  },
  publishBody: {
    id: "reports.packs.builder.publishBody",
    defaultMessage:
      "The PDF is rendered again from the same ledger snapshot without the Draft watermark, then frozen: later postings never change it.",
    description: "Body of the publish dialog",
  },
  refresh: {
    id: "reports.packs.builder.refresh",
    defaultMessage: "Refresh",
    description: "Reloads the runs",
  },
  sectionLine: {
    id: "reports.packs.builder.sectionLine",
    defaultMessage: "{position}. {title}",
    description: "A section in the pack contents: position and title",
  },
  glyphDrag: {
    id: "reports.packs.builder.glyphDrag",
    defaultMessage: "⋮⋮",
    description: "Drag handle glyph (decorative)",
  },
  glyphUp: {
    id: "reports.packs.builder.glyphUp",
    defaultMessage: "↑",
    description: "Move up glyph",
  },
  glyphDown: {
    id: "reports.packs.builder.glyphDown",
    defaultMessage: "↓",
    description: "Move down glyph",
  },
  glyphRemove: {
    id: "reports.packs.builder.glyphRemove",
    defaultMessage: "✕",
    description: "Remove glyph",
  },
  none: {
    id: "reports.packs.builder.none",
    defaultMessage: "—",
    description: "No value",
  },
  period: {
    id: "reports.packs.builder.period",
    defaultMessage: "{from} to {to}",
    description: "A period",
  },
});
