import { defineMessages } from "@/i18n";

/** The onboarding / offboarding checklist (M-04-T11, wireframe m04-470). Task titles and the
 * accessible row names come from the API in the person's language (M-04-T13 copy). */
export const ckm = defineMessages({
  heading: {
    id: "people.onboarding.checklist.heading",
    defaultMessage: "Checklists",
    description: "Heading of the profile's Onboarding tab",
  },
  loading: {
    id: "people.onboarding.checklist.loading",
    defaultMessage: "Loading the checklists…",
    description: "Loading state",
  },
  failed: {
    id: "people.onboarding.checklist.failed",
    defaultMessage: "The checklists couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "people.onboarding.checklist.retry",
    defaultMessage: "Try again",
    description: "Button",
  },
  empty: {
    id: "people.onboarding.checklist.empty",
    defaultMessage:
      "No checklist yet. One is created from the default template when the worker is activated or terminated.",
    description: "Empty state",
  },
  choose: {
    id: "people.onboarding.checklist.choose",
    defaultMessage: "Checklist",
    description: "Label of the checklist picker",
  },
  option: {
    id: "people.onboarding.checklist.option",
    defaultMessage: "{name} — {kind, select, onboarding {hired} other {last day}} {date}",
    description: "A checklist in the picker",
  },
  template: {
    id: "people.onboarding.checklist.template",
    defaultMessage:
      "Created from the template “{name}” on the {kind, select, onboarding {hire date} other {last day}}, {date}.",
    description: "Where the checklist came from",
  },
  complete: {
    id: "people.onboarding.checklist.complete",
    defaultMessage: "✓ Checklist complete: every required task is done.",
    description: "Notice when the checklist is complete",
  },
  requiredOpen: {
    id: "people.onboarding.checklist.requiredOpen",
    defaultMessage:
      "{count, plural, one {# required task is still open.} other {# required tasks are still open.}}",
    description: "Required tasks left",
  },
  progress: {
    id: "people.onboarding.checklist.progress",
    defaultMessage: "{text} ({percent}%)",
    description: "Progress sentence (from the server) and the percentage",
  },
  filters: {
    id: "people.onboarding.checklist.filters",
    defaultMessage: "Show",
    description: "Accessible name of the filter buttons",
  },
  filter: {
    id: "people.onboarding.checklist.filter",
    defaultMessage: "{filter, select, all {All} mine {Mine} other {Overdue}} ({count})",
    description: "Filter button with its count",
  },
  tasks: {
    id: "people.onboarding.checklist.tasks",
    defaultMessage: "Tasks",
    description: "Accessible name of the task list",
  },
  status: {
    id: "people.onboarding.checklist.status",
    defaultMessage:
      "{status, select, done {✓ Done} skipped {↷ Skipped} overdue {⚠ Overdue {days, plural, one {# day} other {# days}}} other {○ Open}}",
    description: "Task status chip (icon + word, never colour alone)",
  },
  required: {
    id: "people.onboarding.checklist.required",
    defaultMessage: "Required",
    description: "Tag of a required task",
  },
  owner: {
    id: "people.onboarding.checklist.owner",
    defaultMessage: "Assignee: {owner}",
    description: "Owner role of a task",
  },
  due: {
    id: "people.onboarding.checklist.due",
    defaultMessage: "Due {date}",
    description: "Due date of a task",
  },
  doneBy: {
    id: "people.onboarding.checklist.doneBy",
    defaultMessage: "{name} · {date}",
    description: "Who completed or skipped the task, and when",
  },
  noTasks: {
    id: "people.onboarding.checklist.noTasks",
    defaultMessage: "No task matches this filter.",
    description: "Empty filtered list",
  },
  completeTask: {
    id: "people.onboarding.checklist.completeTask",
    defaultMessage: "Complete…",
    description: "Button: open the complete dialog",
  },
  skipTask: {
    id: "people.onboarding.checklist.skipTask",
    defaultMessage: "Skip…",
    description: "Button: open the skip dialog",
  },
  reopen: {
    id: "people.onboarding.checklist.reopen",
    defaultMessage: "Reopen",
    description: "Button",
  },
  actionFor: {
    id: "people.onboarding.checklist.actionFor",
    defaultMessage: "{action, select, complete {Complete} skip {Skip} other {Reopen}} “{task}”",
    description: "Accessible name of a task action",
  },
  dialogTitle: {
    id: "people.onboarding.checklist.dialogTitle",
    defaultMessage: "{action, select, complete {Complete a task} other {Skip a task}}",
    description: "Dialog title",
  },
  note: {
    id: "people.onboarding.checklist.note",
    defaultMessage:
      "{action, select, complete {Note (optional)} other {Why is it skipped? (required)}}",
    description: "Note field label",
  },
  noteRequired: {
    id: "people.onboarding.checklist.noteRequired",
    defaultMessage: "Say why the task is skipped.",
    description: "Inline error",
  },
  cancel: {
    id: "people.onboarding.checklist.cancel",
    defaultMessage: "Cancel",
    description: "Button",
  },
  confirm: {
    id: "people.onboarding.checklist.confirm",
    defaultMessage: "{action, select, complete {Mark as done} other {Skip the task}}",
    description: "Dialog confirm button",
  },
  close: {
    id: "people.onboarding.checklist.close",
    defaultMessage: "Close",
    description: "Dialog close",
  },
  saved: {
    id: "people.onboarding.checklist.saved",
    defaultMessage:
      "“{task}” {action, select, complete {done} skip {skipped} other {reopened}}. {progress}",
    description: "Live announcement after an action, with the new progress sentence",
  },
  actionFailed: {
    id: "people.onboarding.checklist.actionFailed",
    defaultMessage: "The task couldn't be changed.",
    description: "Error",
  },
  readOnly: {
    id: "people.onboarding.checklist.readOnly",
    defaultMessage: "You can see this checklist; changing tasks needs HR access.",
    description: "Notice for read-only people",
  },
});
