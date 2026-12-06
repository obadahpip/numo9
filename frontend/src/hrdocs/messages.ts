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
