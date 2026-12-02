import { defineMessages } from "@/i18n";

/** Billable items picker, project "Invoice unbilled" and the billed badge (J-03-T08). */
export const bm = defineMessages({
  open: {
    id: "billable.picker.open",
    defaultMessage: "Add billable items",
    description: "Button in the invoice editor: open the billable time and expenses picker",
  },
  title: {
    id: "billable.picker.title",
    defaultMessage: "Add billable items — {customer}",
    description: "Title of the billable items drawer, with the invoice's customer",
  },
  intro: {
    id: "billable.picker.intro",
    defaultMessage:
      "Approved billable time and expenses not yet invoiced, for this customer, in {currency}.",
    description: "Description of the billable items drawer",
  },
  close: {
    id: "billable.picker.close",
    defaultMessage: "Close",
    description: "Close the billable items drawer",
  },
  project: {
    id: "billable.picker.project",
    defaultMessage: "Project",
    description: "Filter of the billable items: the project",
  },
  projectLabel: {
    id: "billable.picker.projectLabel",
    defaultMessage: "{code} {name}",
    description: "A project as listed: its code and name",
  },
  allProjects: {
    id: "billable.picker.allProjects",
    defaultMessage: "All projects",
    description: "Project filter option: every project",
  },
  until: {
    id: "billable.picker.until",
    defaultMessage: "Up to",
    description: "Filter of the billable items: entries up to this date",
  },
  kinds: {
    id: "billable.picker.kinds",
    defaultMessage: "Show",
    description: "Filter of the billable items: time, expenses or both",
  },
  kindsBoth: {
    id: "billable.picker.kindsBoth",
    defaultMessage: "Time and expenses",
    description: "Kinds filter option",
  },
  kindsTime: {
    id: "billable.picker.kindsTime",
    defaultMessage: "Time only",
    description: "Kinds filter option",
  },
  kindsExpenses: {
    id: "billable.picker.kindsExpenses",
    defaultMessage: "Expenses only",
    description: "Kinds filter option",
  },
  selectAll: {
    id: "billable.picker.selectAll",
    defaultMessage: "Select all ({count})",
    description: "Checkbox: select every addable item",
  },
  selectProject: {
    id: "billable.picker.selectProject",
    defaultMessage: "Select all of {project}",
    description: "Accessible name of a project's select-all checkbox",
  },
  selectItem: {
    id: "billable.picker.selectItem",
    defaultMessage: "Select {what} on {date}",
    description: "Accessible name of an item's checkbox",
  },
  expenses: {
    id: "billable.picker.expenses",
    defaultMessage: "Expenses",
    description: "Group heading of the expenses of a project",
  },
  noTask: {
    id: "billable.picker.noTask",
    defaultMessage: "No task",
    description: "Group heading of a project's time without a task",
  },
  empty: {
    id: "billable.picker.empty",
    defaultMessage:
      "Nothing to bill for this customer: approved billable time and billable expenses appear here until they are invoiced.",
    description: "Empty state of the billable items drawer",
  },
  loadFailed: {
    id: "billable.picker.loadFailed",
    defaultMessage: "The billable items couldn't be loaded.",
    description: "Error state of the billable items drawer",
  },
  retry: {
    id: "billable.picker.retry",
    defaultMessage: "Try again",
    description: "Retry loading the billable items",
  },
  grouping: {
    id: "billable.picker.grouping",
    defaultMessage: "Group lines",
    description: "Legend of the grouping options",
  },
  groupEntry: {
    id: "billable.picker.groupEntry",
    defaultMessage: "One line per entry",
    description: "Grouping option",
  },
  groupTask: {
    id: "billable.picker.groupTask",
    defaultMessage: "One line per task",
    description: "Grouping option (expenses: one line per project)",
  },
  groupDay: {
    id: "billable.picker.groupDay",
    defaultMessage: "One line per day",
    description: "Grouping option",
  },
  groupSummary: {
    id: "billable.picker.groupSummary",
    defaultMessage: "One summary line",
    description: "Grouping option (one for time, one for expenses, per project)",
  },
  markup: {
    id: "billable.picker.markup",
    defaultMessage: "Mark-up on expenses (%)",
    description: "Field: percentage added to expenses billed on",
  },
  summary: {
    id: "billable.picker.summary",
    defaultMessage:
      "{count, plural, one {# item} other {# items}} · {hours} h · {lines, plural, one {# line} other {# lines}}",
    description: "Footer of the drawer: what is selected",
  },
  runningTotal: {
    id: "billable.picker.runningTotal",
    defaultMessage: "Running total {amount} (before tax)",
    description: "Footer of the drawer: the total of the lines the selection adds",
  },
  calculating: {
    id: "billable.picker.calculating",
    defaultMessage: "Calculating…",
    description: "The running total is being worked out",
  },
  add: {
    id: "billable.picker.add",
    defaultMessage: "{lines, plural, one {Add # line} other {Add # lines}}",
    description: "Button: add the lines to the invoice",
  },
  adding: {
    id: "billable.picker.adding",
    defaultMessage: "Adding…",
    description: "The lines are being added",
  },
  cancel: {
    id: "billable.picker.cancel",
    defaultMessage: "Cancel",
    description: "Close the drawer without adding",
  },
  added: {
    id: "billable.picker.added",
    defaultMessage:
      "{lines, plural, one {# line added} other {# lines added}} from billable items.",
    description: "Announcement after billable items were added",
  },
  alreadyBilled: {
    id: "billable.picker.alreadyBilled",
    defaultMessage:
      "Some of these items were just billed on another invoice. The list is reloaded: choose again.",
    description: "Refusal when another person billed one of the items first",
  },
  failed: {
    id: "billable.picker.failed",
    defaultMessage: "The items couldn't be added.",
    description: "Generic refusal of the pull",
  },
  chooseCustomer: {
    id: "billable.picker.chooseCustomer",
    defaultMessage: "Choose the customer first: billable items are listed per customer.",
    description: "Hint next to the disabled Add billable items button",
  },
  billedLines: {
    id: "billable.badge.lines",
    defaultMessage:
      "{lines, plural, one {# line carries} other {# lines carry}} billed time or expenses. Removing a line puts its entries back to Approved.",
    description: "Note under the invoice lines about billed entries",
  },
  billed: {
    id: "billable.badge.billed",
    defaultMessage: "Billed",
    description: "Badge on an invoice line or a time entry that is billed",
  },
  billedChip: {
    id: "billable.badge.billedChip",
    defaultMessage: "Billed {count}",
    description: "Status chip of the time approvals list: billed time",
  },
  billedOn: {
    id: "billable.badge.billedOn",
    defaultMessage: "Billed on {invoice}",
    description: "Link from a billed time entry to its invoice",
  },
  unbilledTitle: {
    id: "billable.project.title",
    defaultMessage: "Unbilled work",
    description: "Heading of the project page's unbilled figures",
  },
  unbilledTime: {
    id: "billable.project.time",
    defaultMessage: "Unbilled time",
    description: "Figure label",
  },
  unbilledTimeValue: {
    id: "billable.project.timeValue",
    defaultMessage: "{hours} h · {amount}",
    description: "Unbilled hours and their value",
  },
  unbilledExpenses: {
    id: "billable.project.expenses",
    defaultMessage: "Unbilled expenses",
    description: "Figure label",
  },
  invoiceUnbilled: {
    id: "billable.project.invoice",
    defaultMessage: "Invoice unbilled",
    description: "Button on the project page: a draft invoice with the picker on this project",
  },
  noCustomer: {
    id: "billable.project.noCustomer",
    defaultMessage: "Set the project's customer to invoice its time and expenses.",
    description: "Why Invoice unbilled is not offered on an internal project",
  },
  wipReport: {
    id: "billable.project.wipReport",
    defaultMessage: "Unbilled WIP report",
    description: "Link to the unbilled work-in-progress report",
  },
});
