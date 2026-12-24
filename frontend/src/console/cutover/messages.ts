import { defineMessages } from "@/i18n";

export const m = defineMessages({
  crumb: {
    id: "console.cutover.crumb",
    defaultMessage: "Platform console · Cut-over",
    description: "Breadcrumb",
  },
  title: {
    id: "console.cutover.title",
    defaultMessage: "Cut-over checklist",
    description: "Heading",
  },
  intro: {
    id: "console.cutover.intro",
    defaultMessage:
      "The go-live steps from the cut-over runbook, in order. Each step records who started and finished it and when; roll back or skip with a note.",
    description: "Text under the heading",
  },
  gateOpen: {
    id: "console.cutover.gateOpen",
    defaultMessage: "Go/no-go not decided: no step can start before CO-00 is done.",
    description: "Gate banner while the go/no-go step isn't done",
  },
  gateGo: {
    id: "console.cutover.gateGo",
    defaultMessage: "Go decided: run the steps in order.",
    description: "Gate banner once the go/no-go step is done",
  },
  progress: {
    id: "console.cutover.progress",
    defaultMessage:
      "{done} of {total} steps closed · planned {planned} min · actual so far {actual} min",
    description: "Totals line",
  },
  step: { id: "console.cutover.col.step", defaultMessage: "Step", description: "Column" },
  owner: { id: "console.cutover.col.owner", defaultMessage: "Owner", description: "Column" },
  time: {
    id: "console.cutover.col.time",
    defaultMessage: "Planned / actual",
    description: "Column",
  },
  status: { id: "console.cutover.col.status", defaultMessage: "Status", description: "Column" },
  actions: { id: "console.cutover.col.actions", defaultMessage: "Actions", description: "Column" },
  check: {
    id: "console.cutover.check",
    defaultMessage: "Verify: {text}",
    description: "What proves the step worked",
  },
  stepHead: {
    id: "console.cutover.stepHead",
    defaultMessage: "{key} · {phase}",
    description: "Step id and phase, e.g. CO-03 · Deploy",
  },
  rollback: {
    id: "console.cutover.rollback",
    defaultMessage: "Rollback: {text}",
    description: "Step rollback note",
  },
  minutes: {
    id: "console.cutover.minutes",
    defaultMessage: "{planned} min / {actual}",
    description: "Planned and actual minutes",
  },
  actualNone: { id: "console.cutover.actualNone", defaultMessage: "—", description: "No time yet" },
  actualMin: {
    id: "console.cutover.actualMin",
    defaultMessage: "{minutes} min",
    description: "Actual minutes",
  },
  running: {
    id: "console.cutover.runningFor",
    defaultMessage: "running {minutes} min",
    description: "Live timer of a running step",
  },
  statusName: {
    id: "console.cutover.status",
    defaultMessage:
      "{status, select, pending {Pending} running {Running} done {Done} rolled_back {Rolled back} skipped {Skipped} other {{status}}}",
    description: "Step status",
  },
  by: {
    id: "console.cutover.by",
    defaultMessage:
      "Started by {started}{finished, select, none {} other {, closed by {finished}}}",
    description: "Who started and closed a step",
  },
  ownerUnset: {
    id: "console.cutover.ownerUnset",
    defaultMessage: "{role} (not named yet)",
    description: "Owner cell before a name is set",
  },
  ownerNamed: {
    id: "console.cutover.ownerNamed",
    defaultMessage: "{name} ({role})",
    description: "Owner cell",
  },
  name: { id: "console.cutover.name", defaultMessage: "Name owner", description: "Button" },
  nameLabel: {
    id: "console.cutover.nameLabel",
    defaultMessage: "Owner of {key}",
    description: "Owner name field label",
  },
  save: { id: "console.cutover.save", defaultMessage: "Save", description: "Button" },
  action: {
    id: "console.cutover.action",
    defaultMessage:
      "{action, select, start {Start} finish {Done} roll_back {Roll back} skip {Skip} reopen {Reopen} other {{action}}}",
    description: "Step action button",
  },
  actionLabel: {
    id: "console.cutover.actionLabel",
    defaultMessage:
      "{action, select, start {Start} finish {Mark done} roll_back {Roll back} skip {Skip} reopen {Reopen} other {{action}}} {key}",
    description: "Accessible name of a step action",
  },
  noteTitle: {
    id: "console.cutover.noteTitle",
    defaultMessage: "{action, select, roll_back {Roll back {key}} skip {Skip {key}} other {{key}}}",
    description: "Note dialog title",
  },
  noteLabel: {
    id: "console.cutover.noteLabel",
    defaultMessage: "What was done and why (required)",
    description: "Note field",
  },
  confirm: { id: "console.cutover.confirm", defaultMessage: "Confirm", description: "Button" },
  cancel: { id: "console.cutover.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "console.cutover.close", defaultMessage: "Close", description: "Dialog close" },
  loading: { id: "console.cutover.loading", defaultMessage: "Loading…", description: "Loading" },
  error: {
    id: "console.cutover.error",
    defaultMessage: "The checklist didn't load. Try again.",
    description: "Error",
  },
  retry: { id: "console.cutover.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "console.cutover.empty",
    defaultMessage:
      "No steps yet. The Numo9 team loads the checklist from the cut-over runbook when the go-live is scheduled.",
    description: "Empty checklist",
  },
  done: {
    id: "console.cutover.doneToast",
    defaultMessage:
      "{key}: {status, select, running {started} done {done} rolled_back {rolled back} skipped {skipped} pending {reopened} other {{status}}}.",
    description: "Announcement after an action",
  },
  readOnly: {
    id: "console.cutover.readOnly",
    defaultMessage: "You can read the checklist; running it needs the cut-over permission.",
    description: "Shown to console users without platform.cutover.manage",
  },
});
