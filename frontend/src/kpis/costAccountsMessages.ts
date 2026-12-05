import { defineMessages } from "@/i18n";

/** The KPI cost-account mapping (H-13-T07, wireframe H-13.3 markers 8–9). */
export const cm = defineMessages({
  pageTitle: {
    id: "kpis.costAccounts.pageTitle",
    defaultMessage: "Cost accounts for KPIs",
    description: "Heading of the page and dialog mapping fixed and variable cost accounts",
  },
  intro: {
    id: "kpis.costAccounts.intro",
    defaultMessage: "Choose which accounts are fixed and variable costs.",
    description: "Explanation under the heading",
  },
  fixed: {
    id: "kpis.costAccounts.fixed",
    defaultMessage: "Fixed costs",
    description: "List heading: accounts treated as fixed costs (break-even, margin of safety)",
  },
  variable: {
    id: "kpis.costAccounts.variable",
    defaultMessage: "Variable costs (besides cost of sales)",
    description: "List heading: accounts treated as variable costs in addition to cost of sales",
  },
  none: {
    id: "kpis.costAccounts.none",
    defaultMessage: "Nothing chosen yet.",
    description: "Empty list of cost accounts",
  },
  add: {
    id: "kpis.costAccounts.add",
    defaultMessage: "Add account or account group",
    description: "Label of the select adding an account or account group to the list",
  },
  addPlaceholder: {
    id: "kpis.costAccounts.addPlaceholder",
    defaultMessage: "Choose…",
    description: "First, empty option of the add select",
  },
  accountsGroup: {
    id: "kpis.costAccounts.accountsGroup",
    defaultMessage: "Accounts",
    description: "Option group of the add select: expense accounts",
  },
  groupsGroup: {
    id: "kpis.costAccounts.groupsGroup",
    defaultMessage: "Account groups (every account of a type)",
    description: "Option group of the add select: expense sub-types",
  },
  account: {
    id: "kpis.costAccounts.account",
    defaultMessage: "{code} · {name}",
    description: "An account in the list or the select",
  },
  accountWithChildren: {
    id: "kpis.costAccounts.accountWithChildren",
    defaultMessage:
      "{code} · {name} (+{count, plural, one {# sub-account} other {# sub-accounts}})",
    description: "A parent account: its sub-accounts count with it",
  },
  group: {
    id: "kpis.costAccounts.group",
    defaultMessage: "Group: {label}",
    description: "An account group (every account of an expense sub-type)",
  },
  remove: {
    id: "kpis.costAccounts.remove",
    defaultMessage: "Remove {item}",
    description: "Accessible name of the button removing an item from the list",
  },
  rule: {
    id: "kpis.costAccounts.rule",
    defaultMessage:
      "A parent account includes its sub-accounts. An account can be fixed or variable, not both.",
    description: "Rule shown under the lists",
  },
  save: {
    id: "kpis.costAccounts.save",
    defaultMessage: "Save",
    description: "Button saving the mapping",
  },
  saved: {
    id: "kpis.costAccounts.saved",
    defaultMessage: "Cost accounts saved.",
    description: "Status after saving",
  },
  failed: {
    id: "kpis.costAccounts.failed",
    defaultMessage: "Nothing was saved. Fix the items marked below.",
    description: "Alert when the server refused the mapping",
  },
  unavailable: {
    id: "kpis.costAccounts.unavailable",
    defaultMessage: "The cost accounts couldn't be loaded.",
    description: "Error when the mapping can't be read",
  },
  lastChange: {
    id: "kpis.costAccounts.lastChange",
    defaultMessage: "Last change: {who}, {date, date, medium}",
    description: "Who changed the mapping last and when (audit log)",
  },
  history: {
    id: "kpis.costAccounts.history",
    defaultMessage: "History",
    description: "Link to the audit log of the mapping",
  },
  back: {
    id: "kpis.costAccounts.back",
    defaultMessage: "Back to Management KPIs",
    description: "Link back to the KPI dashboard",
  },
});
