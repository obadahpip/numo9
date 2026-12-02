import { defineMessages } from "@/i18n";

/** The asset register (I-01-T16): tabs, grid, reconciliation strip, empty states, saved views. */
export const alm = defineMessages({
  title: { id: "assets.list.title", defaultMessage: "Fixed assets", description: "Heading" },
  addAsset: {
    id: "assets.list.addAsset",
    defaultMessage: "Add asset",
    description: "Link to a new asset (keyboard: N)",
  },
  templates: {
    id: "assets.list.templates",
    defaultMessage: "Depreciation templates",
    description: "Link to the depreciation template versions (I-04-T10)",
  },
  importRegister: {
    id: "assets.list.importRegister",
    defaultMessage: "Import register",
    description: "Link to the asset import (CSV or Excel)",
  },
  fromBill: {
    id: "assets.list.fromBill",
    defaultMessage: "Create from a bill",
    description: "Link to the bills list: assets are created from a bill's asset lines",
  },
  startDate: {
    id: "assets.list.startDate",
    defaultMessage:
      "{source, select, conversion {Register starts on {date}, your conversion date.} other {Register starts on {date}, the start of your fiscal year.}}",
    description:
      "Where the register's start date comes from (no setup screen: it is the conversion date)",
  },
  tabs: {
    id: "assets.list.tabs",
    defaultMessage: "Asset status",
    description: "Accessible name of the Draft / Registered / Disposed / All tabs",
  },
  tab: {
    id: "assets.list.tab",
    defaultMessage:
      "{status, select, draft {Draft} registered {Registered} disposed {Disposed} other {All}} ({count, number})",
    description: "A status tab with its count, e.g. Registered (12)",
  },
  caption: {
    id: "assets.list.caption",
    defaultMessage: "Fixed assets",
    description: "Accessible name of the register grid",
  },
  search: {
    id: "assets.list.search",
    defaultMessage: "Search number, name, serial or location",
    description: "Placeholder of the search box (keyboard: /)",
  },
  results: {
    id: "assets.list.results",
    defaultMessage: "{shown, number} of {total, number} assets",
    description: "Live region: rows shown of the matching assets",
  },
  loading: {
    id: "assets.list.loading",
    defaultMessage: "Loading the register…",
    description: "Live region while the list loads",
  },
  typeFilter: { id: "assets.list.typeFilter", defaultMessage: "Type", description: "Filter label" },
  anyType: {
    id: "assets.list.anyType",
    defaultMessage: "Any type",
    description: "Type filter: no filter",
  },
  colNumber: { id: "assets.list.col.number", defaultMessage: "Number", description: "Column" },
  colName: { id: "assets.list.col.name", defaultMessage: "Asset", description: "Column" },
  colType: { id: "assets.list.col.type", defaultMessage: "Type", description: "Column" },
  colInService: {
    id: "assets.list.col.inService",
    defaultMessage: "In service",
    description: "Column: the in-service date",
  },
  colCost: { id: "assets.list.col.cost", defaultMessage: "Cost", description: "Column" },
  colMethod: {
    id: "assets.list.col.method",
    defaultMessage: "Book method",
    description: "Column: the accounting-book amortization method",
  },
  colClass: { id: "assets.list.col.class", defaultMessage: "CCA class", description: "Column" },
  colSerial: { id: "assets.list.col.serial", defaultMessage: "Serial", description: "Column" },
  colLocation: {
    id: "assets.list.col.location",
    defaultMessage: "Location",
    description: "Column",
  },
  colSource: {
    id: "assets.list.col.source",
    defaultMessage: "Source",
    description: "Column: the bill or journal the asset came from",
  },
  colStatus: { id: "assets.list.col.status", defaultMessage: "Status", description: "Column" },
  noDate: {
    id: "assets.list.noDate",
    defaultMessage: "Not set",
    description: "A draft without an in-service date",
  },
  noClass: {
    id: "assets.list.noClass",
    defaultMessage: "None yet",
    description: "A draft without a CCA class",
  },
  total: {
    id: "assets.list.total",
    defaultMessage: "Total cost {amount}",
    description: "The filtered assets' total cost under the grid",
  },
  emptyTitle: {
    id: "assets.list.emptyTitle",
    defaultMessage: "Your fixed-asset register",
    description: "First-run empty state title",
  },
  emptyBody: {
    id: "assets.list.emptyBody",
    defaultMessage:
      "Record what the business owns — furniture, computers, vehicles — with its amortization and CCA class; no setup needed.",
    description: "First-run empty state: one sentence",
  },
  noResults: {
    id: "assets.list.noResults",
    defaultMessage: "No assets match",
    description: "Empty state when filters hide every asset",
  },
  failed: {
    id: "assets.list.failed",
    defaultMessage: "The register didn't load",
    description: "Error state title",
  },
  retry: { id: "assets.list.retry", defaultMessage: "Try again", description: "Retry button" },
  more: { id: "assets.list.more", defaultMessage: "Show more", description: "Next page" },
  readOnly: {
    id: "assets.list.readOnly",
    defaultMessage: "You can see the register; someone with the right to manage assets adds them.",
    description: "Hint for people without assets.manage",
  },
  keyboardHint: {
    id: "assets.list.keyboardHint",
    defaultMessage: "Keyboard: / search · N add · J/K move · Enter open",
    description: "Keyboard shortcuts of the register",
  },
  viewNotSaved: {
    id: "assets.list.viewNotSaved",
    defaultMessage: "The view wasn't saved. Try again.",
    description: "Saving a view failed",
  },
  // ---- reconciliation strip ----
  stripLabel: {
    id: "assets.list.strip.label",
    defaultMessage: "Register and general ledger",
    description: "Accessible name of the reconciliation strip",
  },
  stripLine: {
    id: "assets.list.strip.line",
    defaultMessage: "Register {register} · GL {gl} · Difference {difference}",
    description: "The reconciliation strip: register cost, GL cost and the difference",
  },
  stripBalanced: {
    id: "assets.list.strip.balanced",
    defaultMessage: "Ties to the ledger",
    description: "The strip's status when the difference is 0.00 (shown with a check)",
  },
  stripOut: {
    id: "assets.list.strip.out",
    defaultMessage: "Out of balance",
    description: "The strip's status when there is a difference",
  },
  stripChecking: {
    id: "assets.list.strip.checking",
    defaultMessage: "Checking the register against the ledger…",
    description: "The strip while the reconciliation loads",
  },
  stripFailed: {
    id: "assets.list.strip.failed",
    defaultMessage: "The reconciliation didn't load.",
    description: "The strip when the reconciliation failed",
  },
  stripNoAccess: {
    id: "assets.list.strip.noAccess",
    defaultMessage: "You can't see ledger balances, so the reconciliation is hidden.",
    description: "The strip without access to balances",
  },
  stripDetails: {
    id: "assets.list.strip.details",
    defaultMessage: "Show what's different",
    description: "Drill-down toggle of an out-of-balance strip",
  },
  stripHide: {
    id: "assets.list.strip.hide",
    defaultMessage: "Hide the details",
    description: "Close the drill-down",
  },
  stripType: {
    id: "assets.list.strip.type",
    defaultMessage:
      "{type}: cost {costDifference}, accumulated amortization {accumDifference} ({account})",
    description: "One asset type of the drill-down with its differences",
  },
  stripLineRow: {
    id: "assets.list.strip.lineRow",
    defaultMessage: "Journal {number} on {date} · {account} · {amount} — {description}",
    description: "An offending journal line: not explained by a registered asset",
  },
  stripMore: {
    id: "assets.list.strip.more",
    defaultMessage: "More lines are on the account: open the account's transactions.",
    description: "More offending lines than shown",
  },
});
