import { defineMessages } from "@/i18n";

/** The HR letter template editor (M-05-T08, wireframe m05-480). */
export const tem = defineMessages({
  title: {
    id: "hrdocs.editor.title",
    defaultMessage: "HR letter templates",
    description: "Heading",
  },
  templates: {
    id: "hrdocs.editor.templates",
    defaultMessage: "Templates",
    description: "Heading of the template list",
  },
  meta: {
    id: "hrdocs.editor.meta",
    defaultMessage:
      "{language, select, fr {French (Canada)} other {English (Canada)}}{builtin, select, yes { · Built-in} other {}}",
    description: "Under a template's name: its language, and whether Numo9 seeded it",
  },
  status: {
    id: "hrdocs.editor.status",
    defaultMessage:
      "Version {version, number} · {state, select, saved {Saved} dirty {Unsaved changes} saving {Saving…} other {Not saved}}",
    description: "Version chip with the save state in words",
  },
  fieldButton: {
    id: "hrdocs.editor.fieldButton",
    defaultMessage: "+ {field}{typed, select, yes { (typed in when generating)} other {}}",
    description: "A picker button; typed fields can be typed in the generate dialog",
  },
  name: { id: "hrdocs.editor.name", defaultMessage: "Name", description: "Field label" },
  subject: {
    id: "hrdocs.editor.subject",
    defaultMessage: "Email subject",
    description: "Field label",
  },
  body: { id: "hrdocs.editor.body", defaultMessage: "Letter body", description: "Field label" },
  bodyHint: {
    id: "hrdocs.editor.bodyHint",
    defaultMessage:
      "Plain text with merge tags such as {example}. A blank line starts a new paragraph.",
    description: "Help under the body",
  },
  save: { id: "hrdocs.editor.save", defaultMessage: "Save (Ctrl+S)", description: "Button" },
  discard: { id: "hrdocs.editor.discard", defaultMessage: "Discard", description: "Button" },
  saved: {
    id: "hrdocs.editor.saved",
    defaultMessage: "Saved as version {version, number}.",
    description: "Status after saving",
  },
  refused: {
    id: "hrdocs.editor.refused",
    defaultMessage: "Not saved: {reason}",
    description: "A refused save with the server's reason",
  },
  fix: {
    id: "hrdocs.editor.fix",
    defaultMessage: "✕ Fix before saving:",
    description: "Lead-in of the list of tag problems (red)",
  },
  fields: {
    id: "hrdocs.editor.fields",
    defaultMessage: "Merge fields",
    description: "Heading of the merge-field picker",
  },
  search: {
    id: "hrdocs.editor.search",
    defaultMessage: "Search fields",
    description: "Accessible name of the picker's filter",
  },
  insert: {
    id: "hrdocs.editor.insert",
    defaultMessage: "Insert {field}",
    description: "Accessible name of a picker button: inserts the tag at the cursor",
  },
  preview: {
    id: "hrdocs.editor.preview",
    defaultMessage: "Live preview — sample employee",
    description: "Heading of the preview",
  },
  previewFrame: {
    id: "hrdocs.editor.previewFrame",
    defaultMessage: "Letter preview",
    description: "Title of the preview frame",
  },
  previewHint: {
    id: "hrdocs.editor.previewHint",
    defaultMessage:
      "Letter 8.5 × 11 in with 0.75 in margins and your branding. Updates as you type.",
    description: "Under the preview",
  },
  slotNote: {
    id: "hrdocs.editor.slotNote",
    defaultMessage:
      "⚠ Review: this French version isn't written yet. Letters for French-speaking employees use the English text until you write it here.",
    description: "Amber note on an unwritten French template slot (M-05-T11, gap 42)",
  },
  loading: { id: "hrdocs.editor.loading", defaultMessage: "Loading…", description: "Loading" },
  error: {
    id: "hrdocs.editor.error",
    defaultMessage: "The templates couldn't be loaded.",
    description: "Load error",
  },
  retry: { id: "hrdocs.editor.retry", defaultMessage: "Try again", description: "Button" },
  noFields: {
    id: "hrdocs.editor.noFields",
    defaultMessage: "No field matches.",
    description: "Picker filter with no result",
  },
});

/** The policy library (M-05-T09, wireframe m05-482). */
export const pol = defineMessages({
  title: { id: "hrdocs.policies.title", defaultMessage: "Policy library", description: "Heading" },
  intro: {
    id: "hrdocs.policies.intro",
    defaultMessage:
      "Publish policies employees must read. A new version asks everyone to acknowledge it again.",
    description: "Under the heading",
  },
  newPolicy: {
    id: "hrdocs.policies.newPolicy",
    defaultMessage: "+ New policy",
    description: "Button opening the new-policy form",
  },
  colPolicy: { id: "hrdocs.policies.colPolicy", defaultMessage: "Policy", description: "Column" },
  colVersion: {
    id: "hrdocs.policies.colVersion",
    defaultMessage: "Version",
    description: "Column",
  },
  colPublished: {
    id: "hrdocs.policies.colPublished",
    defaultMessage: "Published",
    description: "Column",
  },
  colAcknowledged: {
    id: "hrdocs.policies.colAcknowledged",
    defaultMessage: "Acknowledged",
    description: "Column",
  },
  colActions: {
    id: "hrdocs.policies.colActions",
    defaultMessage: "Actions",
    description: "Column of row actions",
  },
  versionCell: {
    id: "hrdocs.policies.versionCell",
    defaultMessage:
      "{current, select, none {—} other {v{current}}}{draft, select, none {} other { · v{draft} draft}}",
    description: "Version column: current version and a waiting draft",
  },
  notPublished: {
    id: "hrdocs.policies.notPublished",
    defaultMessage: "Not published yet",
    description: "Published column of a policy with only a draft",
  },
  acknowledgedCell: {
    id: "hrdocs.policies.acknowledgedCell",
    defaultMessage:
      "{done, number} of {total, number} ({percent, number} %){complete, select, yes { ✓} other {}}",
    description: "Count, percent and a check at 100 % — never colour alone",
  },
  barLabel: {
    id: "hrdocs.policies.barLabel",
    defaultMessage: "{title}: {percent, number} % acknowledged",
    description: "Accessible name of the progress bar",
  },
  remind: {
    id: "hrdocs.policies.remind",
    defaultMessage: "Remind {count, number}",
    description: "Row button: remind the employees who haven't acknowledged",
  },
  remindFor: {
    id: "hrdocs.policies.remindFor",
    defaultMessage: "Remind {count, number} — {title}",
    description: "Accessible name of a row's Remind button",
  },
  publishFor: {
    id: "hrdocs.policies.publishFor",
    defaultMessage: "Publish v{version, number}… — {title}",
    description: "Accessible name of a row's Publish button",
  },
  remindAll: {
    id: "hrdocs.policies.remindAll",
    defaultMessage: "Send reminder to {count, number}",
    description: "Detail button",
  },
  reminded: {
    id: "hrdocs.policies.reminded",
    defaultMessage:
      "{count, plural, =0 {Nobody reminded: everyone was reminded in the last 12 hours.} one {# reminder sent.} other {# reminders sent.}}",
    description: "Status after Remind",
  },
  publishDraft: {
    id: "hrdocs.policies.publishDraft",
    defaultMessage: "Publish v{version, number}…",
    description: "Button opening the publish confirmation",
  },
  newVersion: {
    id: "hrdocs.policies.newVersion",
    defaultMessage: "New version",
    description: "Button: start a draft of the next version",
  },
  draftHeading: {
    id: "hrdocs.policies.draftHeading",
    defaultMessage: "Draft of version {version, number}",
    description: "Heading of the draft editor",
  },
  text: { id: "hrdocs.policies.text", defaultMessage: "Policy text", description: "Field label" },
  changeNote: {
    id: "hrdocs.policies.changeNote",
    defaultMessage: "What changed",
    description: "Field label",
  },
  saveDraft: {
    id: "hrdocs.policies.saveDraft",
    defaultMessage: "Save draft",
    description: "Button",
  },
  draftSaved: {
    id: "hrdocs.policies.draftSaved",
    defaultMessage: "Draft saved.",
    description: "Status after saving a draft",
  },
  publishTitle: {
    id: "hrdocs.policies.publishTitle",
    defaultMessage: "Publish version {version, number} of {title}?",
    description: "Publish dialog title",
  },
  resetWarning: {
    id: "hrdocs.policies.resetWarning",
    defaultMessage:
      "{first, select, yes {All {count, number} employees it applies to will be asked to acknowledge it.} other {⚠ Publishing resets acknowledgements: all {count, number} employees it applies to will be asked to acknowledge again. Earlier acknowledgements stay in the history (who, which version, when, from which IP).}}",
    description: "Publish dialog text",
  },
  publish: { id: "hrdocs.policies.publish", defaultMessage: "Publish", description: "Button" },
  cancel: { id: "hrdocs.policies.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "hrdocs.policies.close", defaultMessage: "Close", description: "Dialog close" },
  published: {
    id: "hrdocs.policies.published",
    defaultMessage: "Version {version, number} published. Employees were asked to acknowledge it.",
    description: "Status after publishing",
  },
  detailMeta: {
    id: "hrdocs.policies.detailMeta",
    defaultMessage: "Version {version, number} · published {date} by {person}",
    description: "Under the selected policy's title",
  },
  versions: { id: "hrdocs.policies.versions", defaultMessage: "Versions", description: "Heading" },
  versionRow: {
    id: "hrdocs.policies.versionRow",
    defaultMessage:
      "v{version, number} · {status, select, draft {draft} published {current} other {{acknowledged, number} acknowledged before the next version}}{date, select, none {} other { · {date}}}",
    description: "A version in the history",
  },
  waiting: {
    id: "hrdocs.policies.waiting",
    defaultMessage: "Not acknowledged yet ({count, number})",
    description: "Heading of the outstanding list",
  },
  everyone: {
    id: "hrdocs.policies.everyone",
    defaultMessage: "Everyone has acknowledged the current version.",
    description: "Empty outstanding list",
  },
  waitingNote: {
    id: "hrdocs.policies.waitingNote",
    defaultMessage:
      "{state, select, onLeave {On leave} reminded {Reminded {date}} notAsked {Hired {date} — not asked yet} other {Asked {date}}}",
    description: "Note next to an employee who hasn't acknowledged",
  },
  formTitle: {
    id: "hrdocs.policies.formTitle",
    defaultMessage: "New policy",
    description: "Dialog title",
  },
  fieldTitle: { id: "hrdocs.policies.fieldTitle", defaultMessage: "Title", description: "Label" },
  fieldDescription: {
    id: "hrdocs.policies.fieldDescription",
    defaultMessage: "Description",
    description: "Label",
  },
  appliesTo: {
    id: "hrdocs.policies.appliesTo",
    defaultMessage: "Applies to",
    description: "Legend of the audience choice",
  },
  audienceAll: {
    id: "hrdocs.policies.audienceAll",
    defaultMessage: "All employees",
    description: "Audience option",
  },
  audienceDepartments: {
    id: "hrdocs.policies.audienceDepartments",
    defaultMessage: "Employees of some departments",
    description: "Audience option; the department checkboxes follow",
  },
  create: { id: "hrdocs.policies.create", defaultMessage: "Create draft", description: "Button" },
  created: {
    id: "hrdocs.policies.created",
    defaultMessage: "{title} created as a draft. Publish it when it's ready.",
    description: "Status after creating a policy",
  },
  refused: {
    id: "hrdocs.policies.refused",
    defaultMessage: "Not done: {reason}",
    description: "A refused action with the server's reason",
  },
  empty: {
    id: "hrdocs.policies.empty",
    defaultMessage: "No policies yet. Create the first one with “New policy”.",
    description: "Empty library",
  },
  loading: { id: "hrdocs.policies.loading", defaultMessage: "Loading…", description: "Loading" },
  error: {
    id: "hrdocs.policies.error",
    defaultMessage: "The policies couldn't be loaded.",
    description: "Load error",
  },
  retry: { id: "hrdocs.policies.retry", defaultMessage: "Try again", description: "Button" },
  footnote: {
    id: "hrdocs.policies.footnote",
    defaultMessage:
      "Percent = employees who acknowledged the current version ÷ active employees the policy applies to. Employees acknowledge in self-service.",
    description: "Explains the percentage",
  },
});
